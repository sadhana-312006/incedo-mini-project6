"""Grounded answer generation with application-controlled citations.

The LLM sees numbered evidence blocks and may only cite them as [n]. Citation
details (file, page, chunk, section, table/image id) are attached by the
application from evidence metadata; markers that do not correspond to an
evidence item are removed.

The model ends every answer with a line "Final answer: <short answer>". The
line is removed from the displayed answer and returned separately as
`short_answer`; the benchmark scores that short answer (no second LLM call
is needed to extract it).
"""

import os
import re
import time

from backend import config

logger = config.get_logger("structrag.llm")

INSUFFICIENT_MARKER = "INSUFFICIENT_EVIDENCE"
INSUFFICIENT_MESSAGE = (
    "I could not find sufficient evidence in the indexed documents to answer this question."
)
NOT_ANSWERABLE = "Not answerable"

_client = None


# Text the hosted-API client adds around attached figure images (also shown in the app).
IMAGE_NOTE = ("The images below are the figures of the numbered evidence blocks. "
              "Read them when the block text is incomplete, and cite the block's number.")


def image_caption(label):
    return f"Figure image for evidence [{label}]:" if label is not None else "Figure image:"


class OpenAICompatClient:
    """Hosted chat-completions API (Gemini, Groq, ...) behind the same
    chat() call and response shape as the Ollama client. Images attached to a
    message (Ollama's "images" field) are sent as image parts, each preceded by
    the number of the evidence block it belongs to."""

    def __init__(self, base_url, api_key, min_interval=0.0, timeout=120.0, transport=None):
        import httpx

        self._http = httpx.Client(base_url=base_url.rstrip("/") + "/", timeout=timeout, transport=transport,
                                  headers={"Authorization": f"Bearer {api_key}"})
        self._min_interval = min_interval
        self._last_call = 0.0

    def chat(self, model, messages, options=None, stream=False):
        options = options or {}
        wait = self._min_interval - (time.time() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.time()
        payload = {"model": model,
                   "messages": [self._message(m) for m in messages],
                   "temperature": options.get("temperature", 0.1)}
        if options.get("num_predict"):
            payload["max_tokens"] = options["num_predict"]
        if config.LLM_REASONING_EFFORT:
            payload["reasoning_effort"] = config.LLM_REASONING_EFFORT
        response = self._http.post("chat/completions", json=payload)
        if response.status_code >= 400:
            raise RuntimeError(f"LLM API error {response.status_code}: {' '.join(response.text.split())[:1200]}")
        part = {"message": {"content": response.json()["choices"][0]["message"].get("content") or ""}}
        return iter([part]) if stream else part

    @staticmethod
    def _message(message):
        images = message.get("images") or []
        if not images:
            return {"role": message["role"], "content": message["content"]}
        labels = message.get("image_labels") or [None] * len(images)
        parts = [{"type": "text", "text": message["content"]},
                 {"type": "text", "text": IMAGE_NOTE}]
        for label, path in zip(labels, images):
            parts += [{"type": "text", "text": image_caption(label)}, image_part(path)]
        return {"role": message["role"], "content": parts}

    def list(self):
        return {"models": []}


def get_client():
    global _client
    if _client is None:
        if config.LLM_PROVIDER == "openai_compatible":
            if not (config.LLM_BASE_URL and config.LLM_API_KEY):
                raise RuntimeError("LLM_PROVIDER=openai_compatible needs LLM_BASE_URL and LLM_API_KEY")
            _client = OpenAICompatClient(config.LLM_BASE_URL, config.LLM_API_KEY,
                                         config.LLM_MIN_INTERVAL_SECONDS, config.LLM_TIMEOUT_SECONDS)
        else:
            from ollama import Client

            _client = Client(host=config.LLM_HOST)
    return _client


_TRANSIENT = ("forcibly closed", "connection refused", "connection reset", "connecterror", "readtimeout",
              "remoteprotocolerror", "503", "502", "500", "timed out", "eof", "429", "rate limit")
RETRY_DELAYS = (15, 30, 60, 120, 300)


def chat_with_retry(**kwargs):
    """client.chat(**kwargs), retried after transient server/connection
    failures (Ollama restart, laptop sleep/resume). Other errors are raised."""
    reason = ""
    for attempt, delay in enumerate((0,) + RETRY_DELAYS):
        if delay:
            logger.warning("LLM call failed (attempt %d): %s; retrying in %ds", attempt, reason, delay)
            time.sleep(delay)
        try:
            return get_client().chat(**kwargs)
        except Exception as error:
            reason = " ".join(f"{type(error).__name__}: {error}".split())[:160]
            text = f"{type(error).__name__}: {error}".lower()
            # A used-up daily quota does not come back within the retry window.
            daily_quota = "perday" in text
            if daily_quota or not any(marker in text for marker in _TRANSIENT) or attempt == len(RETRY_DELAYS):
                raise
    raise RuntimeError("unreachable")


SYSTEM_PROMPT = f"""You are StructRAG, a question answering assistant for technical documents.

Rules:
1. Answer the user's question using ONLY the numbered evidence provided. Do not use outside knowledge for factual claims.
2. Every factual sentence must cite its supporting evidence with bracketed numbers such as [1] or [2][3]. Only cite numbers that appear in the evidence list.
3. Do not invent document names, page numbers, values, or citations. Do not write a separate "Sources" list; the application adds it.
4. Tables are given in Markdown. Read the relevant rows and columns carefully; when the question needs the whole table, use all of it. Rows marked with ► matched the question.
5. Figures are given as caption, a machine-generated visual description and OCR text. These may be incomplete or wrong; say so when they conflict, and prefer the caption and the surrounding document text.
6. If the evidence is only partially sufficient, answer what is supported and state clearly what is missing.
7. Only if NONE of the evidence relates to the question, reply with exactly: {INSUFFICIENT_MARKER}
8. Be precise and concise.
9. Finish with one last line of the form "Final answer: <the shortest complete answer>" (a number, name, short phrase or a comma-separated list). If the evidence does not contain the answer, write "Final answer: {NOT_ANSWERABLE}"."""


def format_evidence(evidence, plain=False):
    """Render evidence items as numbered blocks for the prompt. `plain` keeps
    only the number and page in the header (same evidence, less metadata)."""
    blocks = []
    for item in evidence:
        chunk = item["chunk"]
        if plain:
            header = f"[{item['number']}] (page {chunk.page_number})"
        else:
            kind = {"TableItem": "table", "PictureItem": "figure", "SectionHeaderItem": "heading"}.get(chunk.chunk_type, "text")
            header = (f"[{item['number']}] source: {os.path.basename(chunk.source_file)} | page {chunk.page_number} | "
                      f"section: {chunk.section_path or 'n/a'} | type: {kind}")
        blocks.append(f"{header}\n{item['retrieved_content'].strip()}")
    return "\n\n".join(blocks)


def build_user_message(question, context):
    # Small local models follow instructions placed last most reliably.
    return (
        f"EVIDENCE:\n\n{context}\n\n"
        f"QUESTION: {question}\n\n"
        "Answer the question using only the evidence above. End every sentence with the number of the "
        "evidence it comes from, e.g. \"The curve used is P-256 [2].\" Do not start paragraphs with [n]. "
        "Double-check any numbers or comparisons against the evidence before stating them. "
        "Tables contain values row by row: find the matching row and read the requested column. "
        f"Reply only {INSUFFICIENT_MARKER} if none of the evidence relates to the question. "
        "End with a line \"Final answer: ...\".\n\nANSWER:"
    )


def build_user_message_v2(question, context):
    """F7: the 3B model refused too often when the evidence was related but
    needed reading (tables, figure descriptions, lists, counting)."""
    return (
        f"EVIDENCE:\n\n{context}\n\n"
        f"QUESTION: {question}\n\n"
        "Answer using only the evidence above. Read every block carefully: the answer may be in a table "
        "row, a figure description, a list, or may need counting or simple arithmetic over the evidence. "
        "End every sentence with the number of the evidence it comes from, e.g. \"The curve used is P-256 [2].\" "
        "If the evidence answers only part of the question, give that part and say what is missing. "
        f"Reply only {INSUFFICIENT_MARKER} if the evidence is about something else entirely. "
        "End with a line \"Final answer: ...\" (a number, name, short phrase or comma-separated list).\n\nANSWER:"
    )


def build_user_message_v0(question, context):
    """The project's original prompt (backend/llm.py before StructRAG),
    word for word as a single user message, plus rules 9-10 which the pipeline
    needs: numbered references (for application-built citations) and a final
    answer line (for benchmark scoring)."""
    return f"""
You are a document question answering assistant.
Use ONLY the supplied context.

Rules:
1. Do not make up information.
2. If the answer is not present or if the question is irrelevant to the context, point it out.
3. Give precise answers.
4. If multiple contexts mention the answer, combine them.
5. If the question is ambiguous, ask for clarification.
6. For table data, extract the relevant information and present it in a clear format. for example, if the context contains a table with sales data, and the question is about total sales for a specific product, extract the relevant rows and sum the sales figures to provide a clear answer.
7. For image data, caption, ocr text and visual description will be provided in the context. OCR and visual description might not be in the same context or might be incorrect understanding of the image. Use all the information provided to give the best answer you can while also bringing up any inconsistencies in the data.
8. This step is very important: We have to build answer based on references, so while answering, please also mention the source of the information you are using. For example, if you are using information from a chunk with source file "report.pdf" and page number 5 and section "Introduction", please mention that in your answer like this: "According to report.pdf page 5, in the "Introduction" section ...". If you are using information from multiple sources, please mention all of them in your answer.Bonus: Also mention chunk type if it is a table or image. For example, "According to report.pdf page 5, which contains a table about sales data, ...".
9. Each context block starts with its number in square brackets; when you use a block, also write its number, e.g. [2].
10. End with one last line "Final answer: <the shortest complete answer>". If the answer is not present, write "Final answer: {NOT_ANSWERABLE}".
QUESTION:
{question}

CONTEXT:
{context}

ANSWER:
"""


SYSTEM_PROMPT_V3 = f"""You answer questions about documents using only the numbered evidence blocks you are given.
- Every kind of block is evidence: text, tables, figure captions, figure descriptions and text found inside images.
- Many answers need you to count items, compare values or do simple arithmetic across blocks. Do that work.
- Cite the blocks you used by writing their numbers in square brackets.
- Do not use knowledge from outside the evidence and do not invent values.
- Say that the documents do not contain the answer only if no block is related to the question.
- The last line of your reply must be: Final answer: <answer>
  where <answer> is only the answer itself (a number, a name, a short phrase, or a comma-separated list), or {NOT_ANSWERABLE}."""


def build_user_message_v3(question, context):
    """Generation fix round (G9): no copyable example (E6/E9), figure text is
    evidence (E5), counting/arithmetic invited, refusal only when nothing relates."""
    return (
        f"EVIDENCE:\n\n{context}\n\n"
        f"QUESTION: {question}\n\n"
        "Work out the answer from the evidence blocks above, citing their numbers in square brackets. "
        "Then write the last line exactly as: Final answer: <answer>\n\nREPLY:"
    )


def _insert_before_cue(user, extra):
    """Put an extra instruction just before the final reply cue ("ANSWER:" / "REPLY:")."""
    cut = user.rstrip().rfind("\n\n")
    if cut < 0:
        return f"{user}\n\n{extra}"
    return f"{user[:cut]}\n{extra}{user[cut:]}"


def build_messages_from_context(question, context, prompt_version="v1", system_suffix=None):
    """Messages for a prompt id from the registry (backend/prompts.py), without images.
    v0-v3 produce exactly the prompts used in the experiments; question-type
    prompts add their instruction blocks on top of their base prompt;
    `system_suffix` (guardrail hardening) is appended to the system message."""
    from backend import prompts

    spec = prompts.TYPED.get(prompt_version)
    base = spec.base if spec else prompt_version
    if base in ("v3", "v3p"):
        system, user = SYSTEM_PROMPT_V3, build_user_message_v3(question, context)
    elif base == "v0":
        # The original prompt had no system message.
        system, user = None, build_user_message_v0(question, context)
    else:
        builder = build_user_message_v2 if base == "v2" else build_user_message
        system, user = SYSTEM_PROMPT, builder(question, context)
    if spec:
        if spec.system_extra and system:
            system = f"{system}\n{spec.system_extra}"
        if spec.user_extra:
            user = _insert_before_cue(user, spec.user_extra)
    if system_suffix:
        if system:
            system = f"{system}\n\n{system_suffix}"
        else:
            user = f"{system_suffix}\n\n{user}"
    messages = [{"role": "system", "content": system}] if system else []
    messages.append({"role": "user", "content": user})
    return messages


def build_messages(question, evidence, prompt_version="v1", system_suffix=None):
    # "v3p" = prompt v3 with the plain evidence format.
    context = format_evidence(evidence, plain=prompt_version == "v3p")
    messages = build_messages_from_context(question, context, prompt_version, system_suffix)
    _attach_images(messages[-1], evidence)
    return messages, context


def _options():
    return {"num_ctx": config.LLM_NUM_CTX, "temperature": config.LLM_TEMPERATURE,
            "num_predict": config.LLM_MAX_TOKENS}


def request_options():
    """The generation settings that the configured provider actually receives."""
    options = _options()
    if config.LLM_PROVIDER != "openai_compatible":
        return options
    sent = {"temperature": options["temperature"], "max_tokens": options["num_predict"]}
    if config.LLM_REASONING_EFFORT:
        sent["reasoning_effort"] = config.LLM_REASONING_EFFORT
    return sent


_MARKER = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
# "Final answer:" may start its own line or follow a sentence on the same line.
_FINAL_LINE = re.compile(r"\**\s*final answer\s*\**\s*[:：]\s*(.*)$", re.IGNORECASE | re.MULTILINE)


def resolve_citations(answer, evidence):
    """Validate [n] markers against evidence; return (clean_answer, citations).

    Citations are ordered by first use. If the model cited nothing, all
    supplied evidence is listed (flagged cited=False) so sources are never
    hidden."""
    by_number = {item["number"]: item for item in evidence}
    used = []

    def replace(match):
        numbers = [int(n) for n in re.split(r"\s*,\s*", match.group(1))]
        valid = [n for n in numbers if n in by_number]
        for n in valid:
            if n not in used:
                used.append(n)
        return "".join(f"[{n}]" for n in valid)

    clean = _MARKER.sub(replace, answer)
    clean = re.sub(r"[ \t]+([.,;:])", r"\1", clean)
    cited = bool(used)
    numbers = used if cited else [item["number"] for item in evidence]
    citations = []
    for n in numbers:
        citation = dict(by_number[n]["citation"])
        citation.update(marker=n, cited=cited)
        citations.append(citation)
    return clean.strip(), citations


def split_final_answer(raw):
    """Return (answer_without_final_line, short_answer or None)."""
    matches = list(_FINAL_LINE.finditer(raw))
    if not matches:
        return raw.strip(), None
    last = matches[-1]
    short = _MARKER.sub("", last.group(1)).strip().strip("*").strip()
    body = (raw[:last.start()] + raw[last.end():]).strip()
    return body, short or None


def is_insufficient(raw):
    return raw.startswith(INSUFFICIENT_MARKER) or (INSUFFICIENT_MARKER in raw and len(raw) < 80)


def parse_output(raw, evidence):
    """Turn raw model output into the answer record returned to callers."""
    raw = raw.strip()
    if is_insufficient(raw):
        return {"answer": INSUFFICIENT_MESSAGE, "short_answer": NOT_ANSWERABLE, "citations": [],
                "insufficient_evidence": True, "raw_output": raw}
    body, short = split_final_answer(raw.replace(INSUFFICIENT_MARKER, "").strip())
    answer, citations = resolve_citations(body or (short or ""), evidence)
    if short is None:
        # Fall back to the first sentence without citation markers.
        short = _MARKER.sub("", re.split(r"(?<=[.!?])\s", answer, maxsplit=1)[0]).strip()
    return {"answer": answer, "short_answer": short, "citations": citations,
            "insufficient_evidence": short.strip().lower().startswith(NOT_ANSWERABLE.lower())
                                     and not any(c.get("cited") for c in citations),
            "raw_output": raw}


def _labelled_images(evidence):
    """[(evidence number, absolute image path)] of the figures in the evidence:
    the item's own image and the figures inside its structural block."""
    if not config.GENERATION_SUPPORTS_IMAGES:
        return []
    found, seen = [], set()
    for item in evidence:
        paths = item.get("image_paths")
        if paths is None:
            paths = [item["chunk"].image_path] if item["chunk"].image_path else []
        for path in paths:
            absolute = path if os.path.isabs(path) else str(config.PROJECT_ROOT / path)
            if absolute not in seen and os.path.exists(absolute):
                seen.add(absolute)
                found.append((item["number"], absolute))
    return found[:config.MAX_IMAGES]


def _images_for(evidence):
    return [path for _, path in _labelled_images(evidence)]


def _attach_images(message, evidence):
    labelled = _labelled_images(evidence)
    if labelled:
        message["images"] = [path for _, path in labelled]
        if config.LLM_PROVIDER == "openai_compatible":   # the Ollama client accepts no extra keys
            message["image_labels"] = [number for number, _ in labelled]
    return message


def image_part(path, max_side=1024):
    """OpenAI-style image content part: the file as a JPEG data URL, downscaled
    so that its longer side is at most `max_side` pixels."""
    import base64
    import io

    from PIL import Image

    with Image.open(path) as image:
        image = image.convert("RGB")
        image.thumbnail((max_side, max_side))
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=85)
    data = base64.b64encode(buffer.getvalue()).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}}


def _insufficient_result():
    return {"answer": INSUFFICIENT_MESSAGE, "short_answer": NOT_ANSWERABLE, "citations": [],
            "insufficient_evidence": True, "timings": {"generation": 0.0}, "error": None,
            "raw_output": "", "context": "", "prompt": None}


def generate_grounded_answer(question, evidence, prompt_version=None, system_suffix=None):
    """Return {"answer", "short_answer", "citations", "insufficient_evidence",
    "timings", "error", "raw_output", "context", "prompt"}."""
    if not evidence:
        return _insufficient_result()

    messages, context = build_messages(question, evidence, prompt_version or config.PROMPT_VERSION, system_suffix)
    start = time.time()
    try:
        response = chat_with_retry(model=config.GENERATION_MODEL, messages=messages, options=_options())
        raw = response["message"]["content"]
    except Exception as error:
        elapsed = round(time.time() - start, 2)
        logger.error("LLM generation failed (%s): %s", config.GENERATION_MODEL, error)
        return {"answer": f"The language model ({config.GENERATION_MODEL}) could not generate an answer: {error}",
                "short_answer": None, "citations": [], "insufficient_evidence": False,
                "timings": {"generation": elapsed}, "error": str(error), "raw_output": "", "context": context,
                "prompt": messages}
    elapsed = round(time.time() - start, 2)
    logger.info("LLM generation: %.2fs, %d evidence items, %d prompt chars", elapsed, len(evidence), len(context))
    result = parse_output(raw, evidence)
    result.update(timings={"generation": elapsed}, error=None, context=context, prompt=messages)
    return result


def stream_grounded_answer(question, evidence, prompt_version=None, system_suffix=None, prepared=None):
    """Yield ("token", text) events while the model writes, then one
    ("done", result) event with the same fields as generate_grounded_answer.

    Output is held back until it can no longer be the insufficient-evidence
    marker, so that marker is never shown to the user.

    prepared: (messages, context) from build_messages, when the caller has already
    built them (the live pipeline shows exactly these messages to the user)."""
    if not evidence:
        yield ("done", _insufficient_result())
        return
    messages, context = prepared or build_messages(question, evidence, prompt_version or config.PROMPT_VERSION,
                                                   system_suffix)
    start = time.time()
    raw, released = "", False
    try:
        for part in get_client().chat(model=config.GENERATION_MODEL, messages=messages,
                                      options=_options(), stream=True):
            piece = part["message"]["content"]
            raw += piece
            if released:
                yield ("token", piece)
                continue
            stripped = raw.lstrip()
            if stripped.startswith(INSUFFICIENT_MARKER) or INSUFFICIENT_MARKER.startswith(stripped):
                continue  # is, or may still become, the marker
            released = True
            yield ("token", raw)
    except Exception as error:
        logger.error("LLM streaming failed (%s): %s", config.GENERATION_MODEL, error)
        yield ("done", {"answer": f"The language model ({config.GENERATION_MODEL}) could not generate an answer: {error}",
                        "short_answer": None, "citations": [], "insufficient_evidence": False,
                        "timings": {"generation": round(time.time() - start, 2)}, "error": str(error),
                        "raw_output": raw, "context": context, "prompt": messages})
        return
    result = parse_output(raw, evidence)
    result.update(timings={"generation": round(time.time() - start, 2)}, error=None, context=context, prompt=messages)
    yield ("done", result)


def generate_answer(question, contexts):
    """[EXISTING interface] Answer from a pre-formatted context string."""
    try:
        response = get_client().chat(
            model=config.GENERATION_MODEL,
            messages=[{"role": "system", "content": SYSTEM_PROMPT},
                      {"role": "user", "content": build_user_message(question, contexts)}],
            options=_options(),
        )
        return response["message"]["content"]
    except Exception as error:
        logger.error("LLM generation failed: %s", error)
        return f"The language model could not generate an answer: {error}"


def format_sources(citations):
    """'[1] file.pdf — Page 8 (table)' lines for display."""
    lines = []
    for citation in citations:
        kind = {"TableItem": " (table)", "PictureItem": " (figure)"}.get(citation["chunk_type"], "")
        lines.append(f"[{citation['marker']}] {citation['filename']} — Page {citation['page_number']}{kind}")
    return lines
