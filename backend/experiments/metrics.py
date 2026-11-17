"""Evaluation metrics. Every metric here is documented in
docs/research/METRICS.md (a test enforces this).

Page-level relevance: an evidence item is relevant when (document, page) is
one of the question's gold evidence pages. Both flat-chunk baselines and
StructRAG are judged against the same page-level ground truth.

Answer scoring ports the official MMLongBench-Doc eval_score/eval_acc_and_f1
(github.com/mayubo2333/MMLongBench-Doc, eval/eval_score.py). Deviation: the
official pipeline extracts a short answer with GPT-4o; here the generator's own
"Final answer:" line is used, normalised by `extract_prediction`.
"""

import ast
import math
import re
from math import isclose

NOT_ANSWERABLE = "Not answerable"
DEFAULT_KS = (1, 3, 5, 10)


# --- Retrieval ------------------------------------------------------------------------

def retrieval_metrics(ranked_pages, relevant_pages, k):
    """Precision@k, Recall@k, Hit@k, MRR (within k) and nDCG@k.

    ranked_pages: page keys in rank order (may repeat); relevant_pages: set.
    Precision counts items on a relevant page; Recall, MRR, Hit and nDCG use
    distinct pages (a page counts once, at its first occurrence). Returns
    None values when the question has no gold pages (unanswerable)."""
    relevant_pages = set(relevant_pages)
    top = list(ranked_pages)[:k]
    if not relevant_pages:
        return {"precision": None, "recall": None, "hit": None, "mrr": None, "ndcg": None}
    hits = [page in relevant_pages for page in top]
    precision = sum(hits) / k
    found = {page for page in top if page in relevant_pages}
    recall = len(found) / len(relevant_pages)
    mrr = next((1.0 / (rank + 1) for rank, hit in enumerate(hits) if hit), 0.0)
    seen, dcg = set(), 0.0
    for rank, page in enumerate(top):
        if page in relevant_pages and page not in seen:
            dcg += 1.0 / math.log2(rank + 2)
        seen.add(page)
    ideal = sum(1.0 / math.log2(rank + 2) for rank in range(min(k, len(relevant_pages))))
    return {"precision": precision, "recall": recall, "hit": 1.0 if found else 0.0, "mrr": mrr,
            "ndcg": dcg / ideal if ideal else 0.0}


def retrieval_metrics_at(ranked_pages, relevant_pages, ks=DEFAULT_KS):
    """{"recall@5": ..., "precision@5": ..., "hit@5": ..., "mrr@5": ..., "ndcg@5": ...} for each k."""
    result = {}
    for k in ks:
        for name, value in retrieval_metrics(ranked_pages, relevant_pages, k).items():
            result[f"{name}@{k}"] = value
    return result


def context_metrics(context_pages, relevant_pages, context_tokens):
    """What the LLM actually received.

    context_recall: fraction of gold pages present in the final evidence.
    context_precision: fraction of evidence items on a gold page.
    recall_per_1k_tokens: context_recall per 1,000 context tokens (efficiency)."""
    relevant_pages = set(relevant_pages)
    result = {"context_items": len(context_pages), "context_tokens": context_tokens}
    if not relevant_pages:
        result.update(context_recall=None, context_precision=None, recall_per_1k_tokens=None)
        return result
    found = {p for p in context_pages if p in relevant_pages}
    recall = len(found) / len(relevant_pages)
    precision = (sum(p in relevant_pages for p in context_pages) / len(context_pages)) if context_pages else 0.0
    result.update(context_recall=recall, context_precision=precision,
                  recall_per_1k_tokens=(recall / (context_tokens / 1000)) if context_tokens else 0.0)
    return result


def _normalize_text(text):
    text = str(text).lower().replace("’", "'")
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)       # 1,240 -> 1240
    return " ".join(text.split())


def _number_variants(value, answer_format):
    """Spellings of a gold number that count as present: 0.35 also matches
    35%, and 35% also matches 0.35 (the official float rule allows ×100 and ÷100)."""
    try:
        number = float(str(value).strip().rstrip("%").replace(",", ""))
    except ValueError:
        return []
    candidates = {number} if answer_format == "Int" else {number, number * 100, number / 100}
    variants = set()
    for n in candidates:
        if n == int(n):
            variants.add(str(int(n)))
        variants.add(f"{n:.2f}".rstrip("0").rstrip("."))
        variants.add(f"{n:.1f}".rstrip("0").rstrip("."))
    return [v for v in variants if v]


def _contains_value(context, value, answer_format):
    if answer_format in ("Int", "Float"):
        return any(re.search(rf"(?<![\d.]){re.escape(v)}(?![\d])", context)
                   for v in _number_variants(value, answer_format))
    target = _normalize_text(get_clean_string(value))
    return bool(target) and target in context


def context_answer_hit(context_text, gold_answer, answer_format):
    """1.0 if the gold answer appears in the text sent to the LLM, else 0.0.

    Int/Float: the number (or an equivalent ×100/÷100 spelling for Float)
    appears as a whole number. Str: the cleaned answer appears as a substring.
    List: every item appears. None (undefined) for unanswerable questions and
    missing gold answers. This is a lower bound: answers that must be
    computed (counts, sums) can be supported by the context without appearing
    in it verbatim."""
    if gold_answer is None or gold_answer == NOT_ANSWERABLE or not answer_format or answer_format == "None":
        return None
    if answer_format == "Int":
        try:
            if abs(int(float(str(gold_answer).replace(",", "")))) < 10:
                # A single digit occurs almost anywhere (page numbers, list
                # markers), so its presence says nothing: undefined.
                return None
        except ValueError:
            pass
    # Only evidence content counts, not the application's evidence headers
    # ("[3] source: x.pdf | page 5 | section: ...").
    content = "\n".join(line for line in (context_text or "").splitlines()
                        if not re.match(r"^\[\d+\] source: ", line))
    context = _normalize_text(content)
    if not context:
        return 0.0
    if answer_format == "List":
        items = _as_list(gold_answer)
        return 1.0 if items and all(_contains_value(context, item, "Str" if not isfloat(item) else "Float")
                                    for item in items) else 0.0
    return 1.0 if _contains_value(context, gold_answer, answer_format) else 0.0


# --- Token counting ------------------------------------------------------------------

_tokenizer = None
_tokenizer_name = None


def count_tokens(text):
    """Tokens under the generation model's tokenizer (Qwen2.5); falls back to
    len(text)/4 if the tokenizer is unavailable. `tokenizer_name()` reports
    which was used, and it is recorded in the run manifest."""
    global _tokenizer, _tokenizer_name
    if _tokenizer is None:
        try:
            from transformers import AutoTokenizer

            _tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen2.5-3B-Instruct")
            _tokenizer_name = "Qwen/Qwen2.5-3B-Instruct"
        except Exception:
            _tokenizer = False
            _tokenizer_name = "chars/4 approximation"
    if not text:
        return 0
    if _tokenizer is False:
        return max(1, len(text) // 4)
    return len(_tokenizer.encode(text, add_special_tokens=False))


def tokenizer_name():
    count_tokens("x")
    return _tokenizer_name


# --- Answer scoring (official MMLongBench-Doc logic) ---------------------------------------

def levenshtein_distance(s1, s2):
    if len(s1) > len(s2):
        s1, s2 = s2, s1
    distances = range(len(s1) + 1)
    for i2, c2 in enumerate(s2):
        distances_ = [i2 + 1]
        for i1, c1 in enumerate(s1):
            if c1 == c2:
                distances_.append(distances[i1])
            else:
                distances_.append(1 + min((distances[i1], distances[i1 + 1], distances_[-1])))
        distances = distances_
    return distances[-1]


def anls_compute(groundtruth, prediction, threshold=0.5):
    dist = levenshtein_distance(groundtruth, prediction)
    length = max(len(groundtruth.upper()), len(prediction.upper()))
    value = 0.0 if length == 0 else float(dist) / float(length)
    anls = 1.0 - value
    if anls <= threshold:
        anls = 0.0
    return anls


def is_float_equal(reference, prediction, include_percentage=False, is_close=False):
    def get_precision(gt_ans):
        precision = 3
        if "." in str(gt_ans):
            precision = len(str(gt_ans).split(".")[-1])
        return precision

    reference = float(str(reference).strip().rstrip("%").strip())
    try:
        prediction = float(str(prediction).strip().rstrip("%").strip())
    except (TypeError, ValueError):
        return False
    gt_result = [reference / 100, reference, reference * 100] if include_percentage else [reference]
    for item in gt_result:
        try:
            if is_close and isclose(item, prediction, rel_tol=0.01):
                return True
            precision = max(min(get_precision(prediction), get_precision(item)), 2)
            if round(prediction, precision) == round(item, precision):
                return True
        except Exception:
            continue
    return False


def get_clean_string(s):
    # Faithful to the official code, including its no-op unit stripping.
    s = str(s).lower().strip()
    s = re.sub(r"\s*\([^)]*\)", "", s).strip()
    s = re.sub(r"^['\"]|['\"]$", "", s).strip()
    s = s.strip().lstrip("$").strip()
    s = s.strip().rstrip("%").strip()
    return s


def is_exact_match(s):
    flag = False
    if "https://" in s:
        flag = True
    if s.endswith(".py") or s.endswith("ipynb"):
        flag = True
    if s.startswith("page"):
        flag = True
    if re.fullmatch(r"\b\d+(-\d+|\s\d+)?\b", s):
        flag = True
    if "a.m." in s or "p.m." in s:
        flag = True
    if re.fullmatch(r"\b\d{4}[-\s]\d{2}[-\s]\d{2}\b", s):
        flag = True
    if re.fullmatch(r"\b\d{4}[-\s]\d{2}\b", s):
        flag = True
    if re.fullmatch(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", s):
        flag = True
    return flag


def isfloat(num):
    try:
        float(num)
        return True
    except (TypeError, ValueError):
        return False


def _as_list(value):
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value.strip().startswith("["):
        try:
            parsed = ast.literal_eval(value.strip())  # official code uses eval()
            if isinstance(parsed, list):
                return parsed
        except (ValueError, SyntaxError):
            pass
    return [value]


def eval_score(gt, pred, answer_type):
    """Official per-question score in [0, 1]."""
    if answer_type == "Int":
        try:
            gt, pred = int(gt), int(float(pred))
        except (TypeError, ValueError):
            pred = ""
        score = gt == pred
    elif answer_type == "Float":
        try:
            gt = float(get_clean_string(str(gt)))
            pred = float(get_clean_string(str(pred)))
        except (TypeError, ValueError):
            pred = ""
        score = is_float_equal(gt, pred, include_percentage=True, is_close=True)
    elif answer_type in ("Str", "None"):
        gt, pred = get_clean_string(gt), get_clean_string(pred)
        score = (gt == pred) if is_exact_match(gt) else anls_compute(gt, pred)
    else:
        gt, pred = _as_list(gt), _as_list(pred)
        if len(gt) != len(pred):
            score = 0.0
        else:
            gt = sorted(get_clean_string(a) for a in gt)
            pred = sorted(get_clean_string(a) for a in pred)
            if isfloat(gt[0]) or is_exact_match(gt[0]):
                score = "-".join(gt) == "-".join(pred)
            else:
                score = min(anls_compute(g, p) for g, p in zip(gt, pred))
    return float(score)


_NUMBER = re.compile(r"-?\d[\d,]*\.?\d*")


def extract_prediction(short_answer, answer_format):
    """Normalise the generator's "Final answer:" text to the answer format,
    replacing the official GPT-4o extraction step with deterministic rules:
    Int/Float -> first number (thousands separators removed, % kept);
    List -> split on commas/semicolons/' and '; refusals -> "Not answerable"."""
    text = (short_answer or "").strip().rstrip(".").strip()
    if not text or text.lower().startswith(("not answerable", "insufficient", "the evidence does not",
                                            "no answer", "unknown", "cannot be determined")):
        return NOT_ANSWERABLE
    if answer_format in ("Int", "Float"):
        match = _NUMBER.search(text)
        if not match:
            return text
        number = match.group(0).replace(",", "").rstrip(".")
        percent = text[match.end():match.end() + 2].strip().startswith("%")
        return number + ("%" if percent and answer_format == "Float" else "")
    if answer_format == "List":
        if text.startswith("["):
            return text
        parts = [p.strip() for p in re.split(r";|,|\band\b", text) if p.strip()]
        return str(parts)
    return text


def answer_scores(samples):
    """samples: [{"answer": gold, "pred": extracted prediction, "score": float}].

    accuracy: mean score over all questions.
    recall: mean score over answerable questions.
    precision: sum of scores on answerable questions / number of questions the
      system did not refuse. f1: harmonic mean (official definition)."""
    scored = [s for s in samples if "score" in s]
    if not scored:
        return {"accuracy": None, "f1": None, "answer_recall": None, "answer_precision": None}
    accuracy = sum(s["score"] for s in scored) / len(scored)
    answerable = [s for s in scored if s["answer"] != NOT_ANSWERABLE]
    attempted = [s for s in scored if s["pred"] != NOT_ANSWERABLE]
    recall = sum(s["score"] for s in answerable) / len(answerable) if answerable else 0.0
    precision = sum(s["score"] for s in answerable) / len(attempted) if attempted else 0.0
    f1 = 2 * recall * precision / (recall + precision) if recall + precision > 0 else 0.0
    return {"accuracy": accuracy, "f1": f1, "answer_recall": recall, "answer_precision": precision}


def refusal_metrics(samples):
    """How well the system says "Not answerable" exactly when it should.

    refusal_precision: of the questions the system refused, the share that were
    truly unanswerable. refusal_recall: of the unanswerable questions, the share
    the system refused."""
    refused = [s for s in samples if s["pred"] == NOT_ANSWERABLE]
    unanswerable = [s for s in samples if s["answer"] == NOT_ANSWERABLE]
    correct = [s for s in refused if s["answer"] == NOT_ANSWERABLE]
    return {
        "refusal_rate": len(refused) / len(samples) if samples else None,
        "refusal_precision": len(correct) / len(refused) if refused else None,
        "refusal_recall": len(correct) / len(unanswerable) if unanswerable else None,
    }


def citation_precision(cited_pages, relevant_pages):
    """Share of evidence items the answer actually cited ([n] markers) that lie
    on a gold page. None if nothing was cited or the question has no gold pages."""
    relevant_pages = set(relevant_pages)
    if not cited_pages or not relevant_pages:
        return None
    return sum(p in relevant_pages for p in cited_pages) / len(cited_pages)
