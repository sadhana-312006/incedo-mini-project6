"""Statement checks, the short-answer box and weak headings (stubbed NLI model, no database)."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend import config, guardrails, pipeline

BLOCKS = {
    1: "Cleaning\n• The strainer is cleaned weekly by the operator.\n• Only a soft brush may be used.",
    2: "Faults\n•  Error  E-2051 means that the motor temperature is too high.\n• The display flashes red during a fault.",
}
EVIDENCE = [{"number": n, "retrieved_content": text} for n, text in BLOCKS.items()]


def stub(monkeypatch, window=(), bullet=()):
    """NLI stub: a claim containing a `window` phrase is entailed only by a whole block holding
    that phrase, and one containing a `bullet` phrase only by a single bullet holding it."""
    def scores(pairs):
        result = []
        for premise, claim in pairs:
            whole = "\n" in premise
            phrases = window if whole else bullet
            result.append(0.9 if any(p in premise and p in claim for p in phrases) else 0.01)
        return result, "nli"

    monkeypatch.setattr(guardrails, "support_scores", scores)
    monkeypatch.setattr(config, "GROUNDING_THRESHOLD", 0.5)


def check(text):
    return guardrails.check_grounding(text, EVIDENCE)


def test_exact_copy_of_a_bullet_is_confirmed_despite_spacing(monkeypatch):
    stub(monkeypatch)                       # the model rejects everything
    report = check("Error E-2051 means that the motor temperature is too high [2].")
    sentence = report["sentences"][0]
    assert sentence["status"] == "supported" and sentence["score"] == 1.0 and sentence["found_in"] == 2
    assert report["counts"]["cited"] == 1 and report["flagged"] == []


@pytest.mark.parametrize("text", [
    "Error E-2052 means that the motor temperature is too high [2].",       # another number
    "Error E-2051 means that the motor temperature is too low [2].",        # opposite
    "The motor temperature is too high [2].",                               # only part of the bullet
])
def test_near_copies_are_not_confirmed(monkeypatch, text):
    stub(monkeypatch)
    assert check(text)["sentences"][0]["status"] == "unsupported"


def test_exact_copy_keeps_characters_that_change_a_value():
    assert guardrails.normalized("It fell by 1.5 [2].") != guardrails.normalized("It fell by 15.")
    assert guardrails.normalized("The limit is -5 degrees") != guardrails.normalized("The limit is 5 degrees")
    assert guardrails.normalized("It rose by 5%") != guardrails.normalized("It rose by 5")


def test_bullet_only_match_is_possible_and_never_counted_as_supported(monkeypatch):
    stub(monkeypatch, bullet=["strainer"])
    report = check("The strainer needs a weekly clean by its operator [1].")
    sentence = report["sentences"][0]
    assert sentence["status"] == "possible" and sentence["found_in"] == 1
    assert sentence["passage"] == "The strainer is cleaned weekly by the operator."
    assert report["supported"] == 0 and report["supported_ratio"] == 0 and report["counts"]["possible"] == 1
    assert report["unsupported"] == [] and len(report["flagged"]) == 1
    assert check("The strainer needs a weekly clean by its operator.")["sentences"][0]["status"] == "uncited_possible"


def test_wrong_citation_names_the_block_that_backs_the_statement(monkeypatch):
    stub(monkeypatch, window=["E-2051"])
    report = check("Fault E-2051 signals an overheated motor unit [1].")
    sentence = report["sentences"][0]
    assert sentence["status"] == "miscited" and sentence["found_in"] == 2
    assert report["supported"] == 0 and report["counts"]["miscited"] == 1


def test_match_in_the_cited_block_is_preferred_over_another_block(monkeypatch):
    # A weaker match in the cited block must not be reported as a wrong citation.
    stub(monkeypatch, window=["E-2051"], bullet=["strainer"])
    sentence = check("The strainer clears fault E-2051 in most cases [1].")["sentences"][0]
    assert sentence["status"] == "possible" and sentence["found_in"] == 1


def test_counts_add_up_to_the_checked_statements(monkeypatch):
    stub(monkeypatch, window=["E-2051"], bullet=["strainer"])
    report = check("The strainer is cleaned weekly by the operator [1]. Only a soft brush may be used. "
                   "Fault E-2051 signals an overheated motor unit [1]. The strainer wants regular weekly cleaning [1]. "
                   "The warranty lasts for five full years [2].")
    assert report["counts"] == {"cited": 1, "uncited": 1, "possible": 1, "miscited": 1, "not_found": 1}
    assert report["checked"] == sum(report["counts"].values()) == 5 and report["supported"] == 2


def test_strict_mode_keeps_only_confirmed_statements(monkeypatch):
    stub(monkeypatch, window=["E-2051"], bullet=["strainer"])
    answer = ("Only a soft brush may be used [1]. Fault E-2051 signals an overheated motor unit [1]. "
              "The strainer wants regular weekly cleaning [1].")
    report = check(answer)
    cleaned, verdicts = guardrails.apply_grounding_policy(answer, report, mode="strict")
    assert "soft brush" in cleaned and "E-2051" not in cleaned and "strainer" not in cleaned
    assert verdicts[0]["action"] == "redact"
    same, verdicts = guardrails.apply_grounding_policy(answer, report, mode="flag")
    assert same == answer and "1 possible match, 1 wrong citation, 0 not found" in verdicts[0]["detail"]


def test_grounding_set_is_complete():
    cases = json.loads((Path(__file__).parent / "data" / "grounding_cases.json").read_text(encoding="utf-8"))
    assert {d["split"] for d in cases["documents"]} == {"develop", "confirm"}
    assert all(d["true"] and d["false"] for d in cases["documents"])
    assert {c["expected"] for c in cases["citations"]["cases"]} == {
        "supported", "miscited", "uncited_supported", "unsupported", "uncited_unsupported"}


def test_personal_data_is_redacted_in_the_statement_list(monkeypatch):
    stub(monkeypatch)
    monkeypatch.setattr(config, "GUARDRAILS_ENABLED", True)
    monkeypatch.setattr(config, "GUARD_PII_OUTPUT", "redact")
    compact = pipeline._compact_grounding(check("Write to jane.doe@example.com for spare parts [1]."))
    assert "[EMAIL]" in compact["sentences"][0]["text"] and "jane.doe" not in json.dumps(compact)


# --- Short answer box ----------------------------------------------------------------------

LONG = ("The concept of government control over surface waters started since the colonial period [2]. "
        "Laws were introduced to regulate water.")


@pytest.mark.parametrize("short, answer, shown", [
    ("240 million tons", "Food output was to reach 240 million tons in 2000 [1].", True),
    ("impeller blocked", "Error E-1047 means the impeller is blocked [1].", True),
    ("Yes", "Yes, the motor is covered for five years [1].", True),
    ("The concept of government control over surface waters started since the colonial period .", LONG, False),
    ("Five years.", "Five years [1].", False),                                # repeats the whole answer
    ("delays, weak implementation, inter-state disputes, optimistic estimates, missing reforms, "
     "poor data, low funding", LONG, False),                                  # too long for a short answer
    ("Not answerable", LONG, False), ("", LONG, False), (None, LONG, False),
])
def test_short_answer_is_shown_only_when_it_adds_something(short, answer, shown):
    assert pipeline.show_short_answer(short, answer) is shown


def test_short_answer_spacing_is_tidied():
    assert pipeline.tidy_short_answer("since the colonial period .") == "since the colonial period."
    assert pipeline.tidy_short_answer("1.5 %, 3") == "1.5 %, 3" and pipeline.tidy_short_answer(None) is None


# --- Weak headings -------------------------------------------------------------------------

def _item(number, chunk_type, score, members=()):
    return {"number": number, "chunk": SimpleNamespace(chunk_type=chunk_type), "rerank_score": score,
            "block_members": list(members)}


def test_only_bare_irrelevant_headings_are_dropped_and_items_renumbered():
    evidence = [_item(1, "SectionHeaderItem", -10.0, ["h1"]),            # dropped
                _item(2, "ListItem", -10.0),                            # not a heading
                _item(3, "SectionHeaderItem", -2.0),                    # relevant enough
                _item(4, "SectionHeaderItem", -10.0, ["h2", "text"]),   # carries content
                _item(5, "SectionHeaderItem", None)]                    # no score
    kept, dropped = pipeline.drop_weak_headings(evidence, -8.0)
    assert dropped == 1 and [e["number"] for e in kept] == [1, 2, 3, 4]
    assert [e["rerank_score"] for e in kept] == [-10.0, -2.0, -10.0, None]
    assert evidence[1]["number"] == 2       # cached retrieval results are not modified


def test_the_last_evidence_item_is_never_dropped():
    evidence = [_item(1, "SectionHeaderItem", -10.0)]
    assert pipeline.drop_weak_headings(evidence, -8.0) == (evidence, 0)
