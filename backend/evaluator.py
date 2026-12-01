import json
import re

from backend import config
from backend.llm import chat_with_retry

# The judge sees exactly the evidence the RAG system saw, nothing more.
EVALUATOR_MODEL = config.JUDGE_MODEL


def evaluate_rag(
    question: str,
    retrieved_context: str,
    generated_answer: str,
):
    prompt = f"""
You are an objective evaluator for a Retrieval-Augmented Generation system.

Evaluate the generated answer using ONLY:

1. The user's question
2. The retrieved context
3. The generated answer

Do not use outside knowledge.
Do not assume that a statement is correct merely because it sounds reasonable.
Do not penalize the answer for information that is absent from the retrieved context.

Your task is to evaluate the quality of the generated answer relative to the retrieved context.

QUESTION:
{question}

RETRIEVED CONTEXT:
{retrieved_context}

GENERATED ANSWER:
{generated_answer}

Evaluate the following criteria.

1. CONTEXT RELEVANCE

Determine whether the retrieved context contains information relevant to answering
the question.

- Score 0 if the context is empty or completely irrelevant.
- Give a higher score when the context contains information directly useful for answering
  the question.
- Evaluate only the context provided above.

2. FAITHFULNESS

Determine whether the claims in the generated answer are supported by the retrieved
context.

- Penalize unsupported claims, hallucinations, contradictions, and invented details.
- A claim is supported only if it can be reasonably verified from the retrieved context.
- Do not use outside knowledge.
- If the answer correctly states that the context does not contain enough information,
  do not penalize it for refusing to speculate.

3. ANSWER RELEVANCE

Determine whether the generated answer directly addresses the user's question.

- Penalize irrelevant information, unnecessary digressions, and failure to answer the question.
- Give a high score when the answer is focused and directly useful.

4. ANSWER COMPLETENESS

Determine whether the generated answer covers the important information available
in the retrieved context that is necessary to answer the question.

- Evaluate completeness only against the retrieved context.
- Do not assume that information missing from the retrieved context should have been included.
- Penalize the omission of important information that is present in the retrieved context.

5. CITATION CORRECTNESS

The answer cites evidence with bracketed numbers such as [1]; each evidence block in the
retrieved context starts with its number.

- Score 5 if every cited number points to evidence that supports the cited statement.
- Penalize citations that point to evidence which does not support the statement,
  and factual statements that carry no citation.
- If the answer states that there is insufficient evidence and cites nothing, score 5.

6. UNSUPPORTED CLAIMS

Identify every meaningful claim in the generated answer that is not supported by
the retrieved context.

For each unsupported claim, briefly explain why it is unsupported.

If there are no unsupported claims, return an empty list.

SCORING SCALE:

0 = Completely absent, incorrect, or unsupported
1 = Very poor
2 = Poor
3 = Partially acceptable
4 = Good
5 = Excellent

The following five criteria must receive integer scores from 0 to 5:

- context_relevance
- faithfulness
- answer_relevance
- answer_completeness
- citation_correctness

Calculate the overall answer quality using this exact formula:

overall_score =
(
    context_relevance.score
    + faithfulness.score
    + answer_relevance.score
    + answer_completeness.score
) / 4

Round overall_score to two decimal places.

Important rules:

- If the retrieved context is empty, context_relevance.score must be 0.
- If the answer contains unsupported claims, list them explicitly.
- If there are no unsupported claims, return an empty list.
- Do not use outside knowledge.
- Return only valid JSON.
- Do not include Markdown code fences.
- Do not include text outside the JSON object.
- Follow the exact JSON structure below.

Return JSON in exactly this structure:

{{
    "answer_quality": {{
        "overall_score": 0.0,
        "reason": ""
    }},
    "context_relevance": {{
        "score": 0,
        "reason": ""
    }},
    "faithfulness": {{
        "score": 0,
        "reason": ""
    }},
    "answer_relevance": {{
        "score": 0,
        "reason": ""
    }},
    "answer_completeness": {{
        "score": 0,
        "reason": ""
    }},
    "citation_correctness": {{
        "score": 0,
        "reason": ""
    }},
    "unsupported_claims": []
}}
"""

    try:
        response = chat_with_retry(
            model=EVALUATOR_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            format="json",
            options={"num_ctx": config.LLM_NUM_CTX, "temperature": 0},
        )

        raw_output = response["message"]["content"]

        try:
            return json.loads(raw_output)

        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", raw_output, re.DOTALL)

            if match:
                return json.loads(match.group(0))

            return {
                "error": "Evaluator returned invalid JSON",
                "raw_output": raw_output,
            }

    except Exception as error:
        return {
            "error": "Evaluator execution failed",
            "details": str(error),
        }

# --- Deterministic claim-level evaluation ------------------------------------------------
#
# Replaces the single 0-5 LLM verdict for live answers. Every score below is
# computed by local classifiers or fixed rules, so the same answer and evidence
# always get the same scores:
#   faithfulness          share of claims supported by ANY evidence block (NLI)
#   citation_correctness  share of cited claims supported by the blocks they cite (NLI)
#   citation_coverage     share of claims that carry a citation
#   context_relevance     best question-evidence relevance (cross-encoder, sigmoid)
#   answer_relevance      question-answer relevance (cross-encoder, sigmoid)
#   completeness          optional yes/no check by the local judge model at
#                         temperature 0 (EVAL_LLM_COMPLETENESS=true), else None
#   overall               fixed weighted mean of the available scores

OVERALL_WEIGHTS = {"faithfulness": 0.35, "citation_correctness": 0.25, "answer_relevance": 0.15,
                   "context_relevance": 0.15, "citation_coverage": 0.10}


def _sigmoid(value):
    import math

    return 1.0 / (1.0 + math.exp(-float(value)))


def relevance(question, texts):
    """Cross-encoder relevance of each text to the question, mapped to 0..1."""
    if not texts:
        return []
    from backend.embeddings import get_reranker

    scores = get_reranker().predict([[question, t[:2000]] for t in texts], show_progress_bar=False)
    return [_sigmoid(s) for s in scores]


def _completeness_check(question, answer):
    prompt = ("Question: " + question + "\n\nAnswer: " + answer + "\n\nDoes the answer address every part of the "
              "question? Reply with exactly one word: yes or no.")
    response = chat_with_retry(model=EVALUATOR_MODEL, messages=[{"role": "user", "content": prompt}],
                               options={"temperature": 0, "num_predict": 3})
    text = response["message"]["content"].strip().lower()
    return 1.0 if text.startswith("yes") else 0.0 if text.startswith("no") else None


def overall_score(scores, weights=None):
    weights = weights or OVERALL_WEIGHTS
    used = {k: w for k, w in weights.items() if scores.get(k) is not None}
    if not used:
        return None
    return round(sum(scores[k] * w for k, w in used.items()) / sum(used.values()), 4)


def evaluate_answer(question, evidence, answer, relevance_fn=None, support_fn=None):
    """Claim-level evaluation. `evidence` items need "number" and
    "retrieved_content". `relevance_fn(question, texts)` and
    `support_fn(pairs)` can be injected (tests); defaults are the local models."""
    from backend import guardrails

    relevance_fn = relevance_fn or relevance
    if support_fn is not None:
        original = guardrails.support_scores
        guardrails.support_scores = lambda pairs: (support_fn(pairs), "injected")
    try:
        cited_report = guardrails.check_grounding(answer, evidence)
        # Faithfulness: the same claims checked against all evidence, citations ignored.
        plain = [{"number": 1, "retrieved_content": "\n\n".join(e.get("retrieved_content") or "" for e in evidence)}]
        uncited_answer = guardrails._MARKER.sub("", answer)
        all_report = guardrails.check_grounding(uncited_answer, plain) if evidence else None
    finally:
        if support_fn is not None:
            guardrails.support_scores = original

    claims = [s for s in cited_report["sentences"] if s.get("status") != "skipped"]
    cited = [s for s in claims if not s["status"].startswith("uncited_")]
    scores = {
        "faithfulness": None if not all_report or not all_report["checked"] else
        round(all_report["supported"] / all_report["checked"], 4),
        "citation_correctness": None if not cited else
        round(sum(1 for s in cited if s["status"] == "supported") / len(cited), 4),
        "citation_coverage": None if not claims else round(len(cited) / len(claims), 4),
        "context_relevance": None,
        "answer_relevance": None,
        "completeness": None,
    }
    texts = [e.get("retrieved_content") or "" for e in evidence]
    if texts:
        scores["context_relevance"] = round(max(relevance_fn(question, texts)), 4)
    if answer.strip():
        scores["answer_relevance"] = round(relevance_fn(question, [answer])[0], 4)
    if config.EVAL_LLM_COMPLETENESS and answer.strip():
        try:
            scores["completeness"] = _completeness_check(question, answer)
        except Exception as error:
            scores["completeness_error"] = str(error)
    return {
        "method": "claims-v1",
        "scores": scores,
        "overall": overall_score(scores),
        "claims": [{"text": s["text"], "status": s["status"], "score": s.get("score")} for s in claims],
        "unsupported_claims": [s["text"] for s in claims if s["status"].endswith("unsupported")],
        "possible_claims": [s["text"] for s in claims if s["status"].endswith("possible")],
        "miscited_claims": [s["text"] for s in claims if s["status"] == "miscited"],
        "grounding_method": cited_report["method"],
    }
