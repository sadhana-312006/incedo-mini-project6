"""Prompt registry, question-type routing and the optimised prompt selection.

Registry
  Every prompt the system can use has an id. v0-v3 are the prompts developed
  during the project (built in backend/llm.py). The question-type prompts below
  extend v3 with one extra instruction block for a type of question.

Question types (from the question text only, so the prompt is known before
retrieval and can be part of the cache key)
  table | chart | numeric | list | text

Selection
  `python -m backend.experiments optimize-prompts` scores candidate prompts on
  the development split and writes data/prompts/selection.json:
    {"general": "<id>", "by_type": {"table": "<id>", ...}, "generation_model": "<model>", ...}
  It is used only while that model is the configured answer model.
  The live pipeline answers each question with the prompt selected for its type,
  falling back to the general winner, then to PROMPT_VERSION.
"""

import json
import re
from dataclasses import asdict, dataclass, field

from backend import config

QUESTION_TYPES = ("table", "chart", "numeric", "list", "text")


@dataclass
class PromptSpec:
    id: str
    description: str
    base: str                     # built-in prompt the spec builds on (v0..v3)
    question_type: str = "any"    # the type it is written for ("any" = general)
    system_extra: str = ""        # appended to the system message
    user_extra: str = ""          # appended to the user message, before the reply cue
    tags: list = field(default_factory=list)


BUILTIN = {
    "v0": PromptSpec("v0", "The project's original prompt (single user message).", "v0"),
    "v1": PromptSpec("v1", "Grounded prompt with numbered evidence and sentence-level citations.", "v1"),
    "v2": PromptSpec("v2", "v1 plus: read tables/figures/lists, count, prefer partial answers to refusals.", "v2"),
    "v3": PromptSpec("v3", "Short system rules; evidence of every type counts; counting and arithmetic invited.", "v3"),
}

TYPED = {
    "v3_table": PromptSpec(
        "v3_table", "v3 + table reading procedure.", "v3", "table",
        system_extra="- For tables: locate the row that matches the question, then read the requested column. "
                     "Quote the exact cell values you use.",
        user_extra="This question is about tabular data. First identify the matching row(s) and column, "
                   "then answer from those cells only."),
    "v3_chart": PromptSpec(
        "v3_chart", "v3 + figure/chart reading procedure.", "v3", "chart",
        system_extra="- For figures and charts: use the caption, the figure description, the text found in the "
                     "image and any attached image. Read axis labels and legends before reading values.",
        user_extra="This question is about a figure or chart. Use the caption, the description and the text "
                   "inside the image; state the value you read and which block it came from."),
    "v3_numeric": PromptSpec(
        "v3_numeric", "v3 + explicit calculation steps.", "v3", "numeric",
        system_extra="- For numeric questions: write the numbers you use with their units, then the calculation, "
                     "then the result.",
        user_extra="This question needs a number. List the values you use (with citations), show the "
                   "calculation in one line, and give the result with its unit."),
    "v3_list": PromptSpec(
        "v3_list", "v3 + enumerate-then-count procedure.", "v3", "list",
        system_extra="- For list or counting questions: enumerate every matching item from the evidence before "
                     "answering; do not skip items that appear in tables or figures.",
        user_extra="This question asks for several items. Enumerate every matching item with its citation, "
                   "then give the complete list (or the count) in the final answer."),
    "v3_text": PromptSpec(
        "v3_text", "v3 + concise direct answer.", "v3", "text",
        system_extra="- For descriptive questions: answer directly in two to four sentences.",
        user_extra="Answer directly and concisely; every sentence must cite its evidence block."),
}

REGISTRY = {**BUILTIN, **TYPED}


def get(prompt_id):
    return REGISTRY.get(prompt_id)


def is_known(prompt_id):
    return prompt_id in REGISTRY or prompt_id == "v3p"


# --- Question type routing ------------------------------------------------------------

_LIST_WORDS = re.compile(r"\b(list|name all|enumerate|which (?:\w+ )?(?:are|were)|what are the|how many)\b", re.I)


def question_type(query):
    """Route a question to a prompt type from its wording."""
    from backend.retrieval import analyze_query, answer_type

    analysis = analyze_query(query)
    kind = answer_type(query)
    if analysis.wants_image:
        return "chart"
    if any(r.startswith("table:") for r in analysis.references) or re.search(r"\b(table|row|column)s?\b", query, re.I):
        return "table"
    if re.search(r"\bhow many\b", query, re.I) or kind == "list" or _LIST_WORDS.search(query):
        return "list"
    if kind in ("number", "percent"):
        return "numeric"
    if analysis.wants_table:
        return "table"
    return "text"


# --- Selection --------------------------------------------------------------------------

def load_selection(path=None):
    path = path or config.PROMPT_SELECTION_PATH
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def save_selection(selection, path=None):
    path = path or config.PROMPT_SELECTION_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(selection, handle, indent=2, default=str)
    return path


def selection_matches_model(selection):
    """Prompts are tuned for one answer model; another model keeps the default prompt."""
    model = (selection or {}).get("generation_model")
    return bool(selection) and (not model or model == config.GENERATION_MODEL)


def resolve(query):
    """Prompt for a live question: {"prompt_id", "question_type", "source"}.
    source = "optimised-type" | "optimised-general" | "kept" (tested, and the current
    prompt stays in use for this type) | "default" (no test result for this model)."""
    kind = question_type(query)
    selection = load_selection() if config.PROMPT_ROUTING else None
    if selection_matches_model(selection):
        typed = (selection.get("by_type") or {}).get(kind)
        if typed and is_known(typed) and typed != selection.get("general"):
            return {"prompt_id": typed, "question_type": kind, "source": "optimised-type"}
        general = selection.get("general")
        if general and is_known(general):
            source = "kept" if general == selection.get("baseline") else "optimised-general"
            return {"prompt_id": general, "question_type": kind, "source": source}
    return {"prompt_id": config.PROMPT_VERSION, "question_type": kind, "source": "default"}


def render_preview(prompt_id):
    """The full prompt text with placeholder evidence and question, for display."""
    from backend.llm import build_messages_from_context

    messages = build_messages_from_context("<QUESTION>", "<EVIDENCE BLOCKS: [1] ..., [2] ...>", prompt_id)
    return [{"role": m["role"], "content": m["content"]} for m in messages]


def describe_all():
    selection = load_selection()
    chosen = set()
    active = config.PROMPT_ROUTING and selection_matches_model(selection)
    if active:
        chosen.add(selection.get("general"))
        chosen.update((selection.get("by_type") or {}).values())
    items = []
    for spec in REGISTRY.values():
        entry = asdict(spec)
        entry["selected"] = spec.id in chosen
        try:
            entry["messages"] = render_preview(spec.id)
        except Exception as error:   # never break the page over one prompt
            entry["messages"] = [{"role": "error", "content": str(error)}]
        items.append(entry)
    return {"prompts": items, "selection": selection, "selection_active": active,
            "generation_model": config.GENERATION_MODEL, "routing_enabled": config.PROMPT_ROUTING,
            "default_prompt": config.PROMPT_VERSION, "question_types": list(QUESTION_TYPES)}
