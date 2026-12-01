"""What was sent to the answer model, in a form the web app can display.

The view is made from the very messages passed to the model. Every message is
split into labelled segments; joining a message's segments gives back its exact
text. Nothing is added except the notes that the hosted-API client itself adds
when figure images are attached.

Segment kinds: rules (the base prompt), type (instructions added for this type of
question), security (the guardrail rule), evidence, question, images.
"""

from backend import config, guardrails, prompts


def split_segments(content, parts, default="rules"):
    """Split `content` at the first occurrence of each (kind, text) in `parts`. Earlier
    parts win; text inside an already labelled segment is never relabelled."""
    segments = [(default, content)]
    for kind, needle in parts:
        if not needle:
            continue
        for index, (current, text) in enumerate(segments):
            start = text.find(needle) if current == default else -1
            if start >= 0:
                pieces = [(default, text[:start]), (kind, needle), (default, text[start + len(needle):])]
                segments[index:index + 1] = [piece for piece in pieces if piece[1]]
                break
    return [{"kind": kind, "text": text} for kind, text in segments]


def describe(messages, question, context, route, security_rule=None):
    """The view of `messages`, which must be the messages passed to the model."""
    from backend.llm import IMAGE_NOTE, image_caption, request_options

    spec = prompts.get(route["prompt_id"])
    added = [("type", spec.system_extra), ("type", spec.user_extra)] if spec else []
    view, images = [], []
    for message in messages:
        if message["role"] == "system":
            parts = [("security", security_rule), *added]
        else:
            # Evidence first, so that text inside documents is never taken for an instruction.
            parts = [("evidence", context), ("question", f"QUESTION: {question}"),
                     ("question", f"QUESTION:\n{question}"), ("security", security_rule), *added]
        segments = split_segments(message["content"], parts)
        if message.get("images"):
            labels = message.get("image_labels")
            if labels:      # only the hosted-API client adds text around the images
                segments.append({"kind": "images", "text": "\n\n" + IMAGE_NOTE})
                segments += [{"kind": "images", "text": f"\n{image_caption(n)} (image)"} for n in labels]
            images += labels or [None] * len(message["images"])
        view.append({"role": message["role"], "segments": segments})
    characters = sum(len(message["content"]) for message in messages)
    return {"sent": True, "from_cache": False, "redacted": False, **route,
            "description": spec.description if spec else "", "model": config.GENERATION_MODEL,
            "hosted": config.LLM_PROVIDER == "openai_compatible", "settings": request_options(),
            "messages": view, "images": images, "characters": characters, "approx_tokens": -(-characters // 4)}


def not_sent(reason):
    """reason: "no_evidence" (the model was not called) or "not_saved" (old cached answer)."""
    return {"sent": False, "from_cache": False, "reason": reason}


def for_storage(view):
    """Copy for the answer cache. A cached answer can be shown to someone who asked a
    similar question, so personal data in the original question is removed."""
    if not view or not view["sent"]:
        return view
    redacted, messages = False, []
    for message in view["messages"]:
        segments = []
        for segment in message["segments"]:
            text, found = guardrails.redact_pii(segment["text"]) if segment["kind"] == "question" else (segment["text"], {})
            redacted = redacted or bool(found)
            segments.append({"kind": segment["kind"], "text": text})
        messages.append({"role": message["role"], "segments": segments})
    return {**view, "messages": messages, "redacted": redacted}
