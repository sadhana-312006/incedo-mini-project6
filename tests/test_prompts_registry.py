"""Prompt registry, message building, selection rule and routing."""

import pytest

from backend import config, llm, prompts


def test_builtin_prompts_are_unchanged():
    """v0-v3 must stay byte-identical to the prompts used in the published experiments."""
    context = "[1] (page 1)\nSome evidence."
    v3 = llm.build_messages_from_context("Q?", context, "v3")
    assert v3 == [{"role": "system", "content": llm.SYSTEM_PROMPT_V3},
                  {"role": "user", "content": llm.build_user_message_v3("Q?", context)}]
    v2 = llm.build_messages_from_context("Q?", context, "v2")
    assert v2 == [{"role": "system", "content": llm.SYSTEM_PROMPT},
                  {"role": "user", "content": llm.build_user_message_v2("Q?", context)}]
    v0 = llm.build_messages_from_context("Q?", context, "v0")
    assert v0 == [{"role": "user", "content": llm.build_user_message_v0("Q?", context)}]


def test_typed_prompt_extends_its_base():
    messages = llm.build_messages_from_context("Q?", "[1] x", "v3_table")
    spec = prompts.get("v3_table")
    assert messages[0]["content"].startswith(llm.SYSTEM_PROMPT_V3) and spec.system_extra in messages[0]["content"]
    user = messages[1]["content"]
    assert spec.user_extra in user and user.rstrip().endswith("REPLY:")
    assert user.index(spec.user_extra) < user.rindex("REPLY:")


def test_system_suffix_is_added():
    with_system = llm.build_messages_from_context("Q?", "[1] x", "v3", system_suffix="SECURITY")
    assert with_system[0]["content"].endswith("SECURITY")
    without_system = llm.build_messages_from_context("Q?", "[1] x", "v0", system_suffix="SECURITY")
    assert len(without_system) == 1 and without_system[0]["content"].startswith("SECURITY")


def test_every_registered_prompt_renders():
    for prompt_id in prompts.REGISTRY:
        assert llm.build_messages_from_context("Q?", "[1] x", prompt_id)[-1]["role"] == "user"


def test_selection_for_another_model_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROMPT_SELECTION_PATH", tmp_path / "selection.json")
    monkeypatch.setattr(config, "PROMPT_ROUTING", True)
    monkeypatch.setattr(config, "GENERATION_MODEL", "model-b")
    monkeypatch.setattr(prompts, "question_type", lambda q: "table")
    prompts.save_selection({"general": "v3", "by_type": {"table": "v3_table"}, "generation_model": "model-a"},
                           tmp_path / "selection.json")
    assert prompts.resolve("q")["source"] == "default"
    listing = prompts.describe_all()
    assert listing["selection_active"] is False and not any(p["selected"] for p in listing["prompts"])
    monkeypatch.setattr(config, "GENERATION_MODEL", "model-a")
    assert prompts.resolve("q")["prompt_id"] == "v3_table"
    assert prompts.describe_all()["selection_active"] is True


def test_resolve_uses_selection(tmp_path, monkeypatch):
    path = tmp_path / "selection.json"
    monkeypatch.setattr(config, "PROMPT_SELECTION_PATH", path)
    monkeypatch.setattr(config, "PROMPT_ROUTING", True)
    monkeypatch.setattr(prompts, "question_type", lambda q: "table")
    assert prompts.resolve("q")["source"] == "default"
    prompts.save_selection({"general": "v3", "by_type": {"table": "v3_table", "text": "v3"}}, path)
    assert prompts.resolve("q") == {"prompt_id": "v3_table", "question_type": "table", "source": "optimised-type"}
    monkeypatch.setattr(prompts, "question_type", lambda q: "text")
    assert prompts.resolve("q")["source"] == "optimised-general"
    monkeypatch.setattr(config, "PROMPT_ROUTING", False)
    assert prompts.resolve("q")["prompt_id"] == config.PROMPT_VERSION


@pytest.mark.integration
@pytest.mark.parametrize("question, kind", [
    ("What is the encryption time in Table 3?", "table"),
    ("What does the chart on page 4 show?", "chart"),
    ("How many components are listed?", "list"),
    ("What percentage of users chose option A?", "numeric"),
    ("Explain the key recovery procedure.", "text"),
])
def test_question_type_routing(question, kind):
    assert prompts.question_type(question) == kind
