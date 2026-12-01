"""Central configuration for StructRAG.

All settings are read from environment variables, with `.env` at the project
root loaded first. Variables already present in the process environment take
precedence over `.env` (tests rely on this to point at a separate database
and index).
"""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env", override=False)


def _str(name, default=""):
    value = os.getenv(name)
    return default if value is None or value.strip() == "" else value.strip()


def _int(name, default):
    try:
        return int(_str(name, str(default)))
    except ValueError:
        return default


def _float(name, default):
    try:
        return float(_str(name, str(default)))
    except ValueError:
        return default


def _bool(name, default):
    value = _str(name, "")
    if not value:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def _path(name, default):
    path = Path(_str(name, default))
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


# --- Storage -----------------------------------------------------------------
DATABASE_URL = _str("DATABASE_URL")
FAISS_INDEX_PATH = _path("FAISS_INDEX_PATH", "rag2_faiss_index.bin")
MAPPING_PATH = _path("MAPPING_PATH", "rag2_chunk_mapping.npy")
# Sidecar describing which embedding model/prefix produced the index.
INDEX_META_PATH = _path("INDEX_META_PATH", str(FAISS_INDEX_PATH) + ".meta.json")
UPLOAD_DIR = _path("UPLOAD_DIR", "uploads")
EXTRACTED_IMAGES_DIR = _path("EXTRACTED_IMAGES_DIR", "extracted_images")
TEMP_BATCH_DIR = _path("TEMP_BATCH_DIR", "temp_batches")
DATA_DIR = _path("DATA_DIR", "data")

# --- Models ------------------------------------------------------------------
EMBEDDING_MODEL = _str("EMBEDDING_MODEL", "BAAI/bge-base-en-v1.5")
EMBEDDING_DIMENSION = _int("EMBEDDING_DIMENSION", 768)
# The existing index was built with this passage prefix; changing it requires
# re-embedding everything, so it is recorded in the index metadata.
EMBEDDING_PASSAGE_PREFIX = os.getenv(
    "EMBEDDING_PASSAGE_PREFIX", "Represent this sentence for retrieval: "
)
EMBEDDING_QUERY_PREFIX = os.getenv(
    "EMBEDDING_QUERY_PREFIX",
    "Represent this sentence for searching relevant passages: ",
)
EMBEDDING_BATCH_SIZE = _int("EMBEDDING_BATCH_SIZE", 16)

RERANKER_MODEL = _str("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")

# "ollama" (local, default) or "openai_compatible" (a hosted chat-completions API such as
# Gemini or Groq; needs LLM_BASE_URL and LLM_API_KEY). Evidence text is sent to that service.
LLM_PROVIDER = _str("LLM_PROVIDER", "ollama").lower()
LLM_BASE_URL = _str("LLM_BASE_URL")
LLM_API_KEY = _str("LLM_API_KEY")
# Minimum spacing between hosted-API calls, to stay inside free-tier rate limits.
LLM_MIN_INTERVAL_SECONDS = _float("LLM_MIN_INTERVAL_SECONDS", 0.0)
LLM_TIMEOUT_SECONDS = _float("LLM_TIMEOUT_SECONDS", 120.0)
# Sent as "reasoning_effort" when set (e.g. "none"), so that a thinking model does not spend
# the LLM_MAX_TOKENS budget before it writes the answer.
LLM_REASONING_EFFORT = _str("LLM_REASONING_EFFORT")
# Experiments only: when set, every system (StructRAG and baselines) answers with this prompt.
PROMPT_OVERRIDE = _str("PROMPT_OVERRIDE")
LLM_HOST = _str("LLM_HOST", "http://localhost:11434")
GENERATION_MODEL = _str("GENERATION_MODEL", "qwen2.5:3b")
GENERATION_SUPPORTS_IMAGES = _bool("GENERATION_SUPPORTS_IMAGES", False)
LLM_NUM_CTX = _int("LLM_NUM_CTX", 8192)
LLM_TEMPERATURE = _float("LLM_TEMPERATURE", 0.1)
# Upper bound on generated tokens: small local models occasionally loop until
# the context window is full; answers here need far fewer tokens.
LLM_MAX_TOKENS = _int("LLM_MAX_TOKENS", 512)
JUDGE_MODEL = _str("JUDGE_MODEL", "qwen2.5:7b")
PROMPT_VERSION = _str("PROMPT_VERSION", "v2")

VISION_MODEL = _str("VISION_MODEL", "microsoft/Florence-2-base")
ENABLE_IMAGE_DESCRIPTION = _bool("ENABLE_IMAGE_DESCRIPTION", True)

# --- Ingestion ---------------------------------------------------------------
# PDF pages read in one go. Docling can run out of memory (std::bad_alloc) after about
# 20 pages and skip the rest, so keep this small.
BATCH_SIZE_PAGES = _int("BATCH_SIZE_PAGES", 4)
MAX_CHUNK_CHARS = _int("MAX_CHUNK_CHARS", 1500)
# SAME_PAGE / SAME_SECTION edges are only stored between elements at most this
# many positions apart, to keep the edge count linear in document size.
RELATION_WINDOW = _int("RELATION_WINDOW", 8)
MIN_IMAGE_SIDE_PX = _int("MIN_IMAGE_SIDE_PX", 32)
TABLE_ROW_CHUNKS = _bool("TABLE_ROW_CHUNKS", True)
# Docling's layout/table models are kept in this plain folder (downloaded on first use).
# The variable deliberately does not start with DOCLING_, which Docling reads itself.
DOCLING_MODELS_DIR = _path("STRUCTRAG_DOCLING_MODELS", str(Path.home() / ".cache" / "docling" / "models"))

# --- Retrieval ---------------------------------------------------------------
DENSE_CANDIDATES = _int("DENSE_CANDIDATES", 30)
BM25_CANDIDATES = _int("BM25_CANDIDATES", 30)
MODALITY_CANDIDATES = _int("MODALITY_CANDIDATES", 5)
RRF_K = _int("RRF_K", 60)
RERANK_CANDIDATES = _int("RERANK_CANDIDATES", 30)
# ms-marco cross-encoders emit logits; below this nothing counts as relevant.
RERANK_MIN_SCORE = _float("RERANK_MIN_SCORE", -6.0)
RERANK_RELATIVE_MARGIN = _float("RERANK_RELATIVE_MARGIN", 7.0)
IDENTIFIER_MATCH_BONUS = _float("IDENTIFIER_MATCH_BONUS", 3.0)
EXPANSION_TOP_N = _int("EXPANSION_TOP_N", 3)
EXPANSION_MAX_PER_ITEM = _int("EXPANSION_MAX_PER_ITEM", 3)
EXPANSION_PENALTY = _float("EXPANSION_PENALTY", 1.5)

# Evidence selector of the live application: "review3" (8-term marginal gain, smaller
# evidence sets) or "v2" (rule-based). Benchmarks define their own settings.
EVIDENCE_SELECTOR = _str("EVIDENCE_SELECTOR", "review3").lower()

# --- Context budget ----------------------------------------------------------
MAX_EVIDENCE_ITEMS = _int("MAX_EVIDENCE_ITEMS", 5)
MIN_EVIDENCE_ITEMS = _int("MIN_EVIDENCE_ITEMS", 3)
MAX_CONTEXT_CHARS = _int("MAX_CONTEXT_CHARS", 14000)
MAX_IMAGES = _int("MAX_IMAGES", 2)
MAX_TABLES = _int("MAX_TABLES", 3)
MAX_TABLE_CHARS = _int("MAX_TABLE_CHARS", 5000)
REDUNDANCY_THRESHOLD = _float("REDUNDANCY_THRESHOLD", 0.8)

LOG_LEVEL = _str("LOG_LEVEL", "INFO")


def _optional(name, default):
    """A model name that can be switched off with "none", "off" or "false"."""
    value = _str(name, default)
    return "" if value.lower() in {"none", "off", "false"} else value


def _list(name, default=""):
    return [part.strip() for part in _str(name, default).split(",") if part.strip()]


# --- API security --------------------------------------------------------------
# Comma-separated keys. Empty = authentication off (local development).
API_KEYS = _list("API_KEYS")
CORS_ORIGINS = _list("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
RATE_LIMIT_PER_MINUTE = _int("RATE_LIMIT_PER_MINUTE", 120)       # all endpoints, per client
ASK_RATE_LIMIT_PER_MINUTE = _int("ASK_RATE_LIMIT_PER_MINUTE", 20)  # question endpoints, per client
MAX_UPLOAD_MB = _int("MAX_UPLOAD_MB", 100)
MAX_QUERY_CHARS = _int("MAX_QUERY_CHARS", 2000)

# --- Guardrails ----------------------------------------------------------------
GUARDRAILS_ENABLED = _bool("GUARDRAILS_ENABLED", True)
# Prompt-injection classifier (Hugging Face, runs locally). "none" = keyword rules only.
GUARD_INJECTION_MODEL = _optional("GUARD_INJECTION_MODEL", "protectai/deberta-v3-base-prompt-injection-v2")
GUARD_INJECTION_THRESHOLD = _float("GUARD_INJECTION_THRESHOLD", 0.9)
# Optional harmful-content check through Ollama, e.g. "llama-guard3:1b". Empty = off.
GUARD_SAFETY_MODEL = _optional("GUARD_SAFETY_MODEL", "")
# PII handling in answers: "redact", "flag" or "off". Questions are always redacted in logs.
GUARD_PII_OUTPUT = _str("GUARD_PII_OUTPUT", "redact").lower()
# "regex" (no extra install) or "presidio" (pip install presidio-analyzer + a spaCy model).
GUARD_PII_ENGINE = _str("GUARD_PII_ENGINE", "regex").lower()
# Scan document elements for hidden instructions at ingestion time. Documents use a
# stricter threshold than questions: technical text is full of imperatives
# ("do not remove the cover"), and a flagged element is kept out of every prompt.
SCAN_DOCUMENTS = _bool("SCAN_DOCUMENTS", True)
GUARD_DOCUMENT_THRESHOLD = _float("GUARD_DOCUMENT_THRESHOLD", 0.98)
# Sentence-level grounding check (NLI cross-encoder, runs locally).
GROUNDING_MODEL = _optional("GROUNDING_MODEL", "cross-encoder/nli-deberta-v3-small")
GROUNDING_MODE = _str("GROUNDING_MODE", "flag").lower()        # "flag", "strict" or "off"
GROUNDING_THRESHOLD = _float("GROUNDING_THRESHOLD", 0.5)       # entailment probability
GROUNDING_MIN_SUPPORTED = _float("GROUNDING_MIN_SUPPORTED", 0.5)  # strict mode: below -> partial/refuse

# --- Answer cache --------------------------------------------------------------
CACHE_ENABLED = _bool("CACHE_ENABLED", True)
SEMANTIC_CACHE = _bool("SEMANTIC_CACHE", True)
SEMANTIC_CACHE_THRESHOLD = _float("SEMANTIC_CACHE_THRESHOLD", 0.95)
CACHE_TTL_HOURS = _float("CACHE_TTL_HOURS", 168)
RETRIEVAL_CACHE_SIZE = _int("RETRIEVAL_CACHE_SIZE", 256)

# --- Prompts -------------------------------------------------------------------
# Live answers use the prompt chosen by `python -m backend.experiments optimize-prompts`
# (per question type) when this is on and a selection exists; otherwise PROMPT_VERSION.
PROMPT_ROUTING = _bool("PROMPT_ROUTING", True)
PROMPT_SELECTION_PATH = _path("PROMPT_SELECTION_PATH", "data/prompts/selection.json")

# Show users the exact prompt sent to the answer model ("Prompt sent" tab). It contains
# the instructions, the question and the evidence; turn it off to keep them internal.
SHOW_SENT_PROMPT = _bool("SHOW_SENT_PROMPT", True)

# --- Evaluation ----------------------------------------------------------------
# The live evaluator is deterministic (NLI + reranker). Set true to add one yes/no
# completeness check by the local judge model (temperature 0).
EVAL_LLM_COMPLETENESS = _bool("EVAL_LLM_COMPLETENESS", False)


def get_logger(name="structrag"):
    logger = logging.getLogger(name)
    root = logging.getLogger("structrag")
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
        )
        root.addHandler(handler)
        root.setLevel(LOG_LEVEL.upper())
        root.propagate = False
    return logger


def require_database_url():
    if not DATABASE_URL:
        raise RuntimeError(
            "DATABASE_URL is not set. Copy .env.example to .env and configure it."
        )
    return DATABASE_URL


for _directory in (UPLOAD_DIR, EXTRACTED_IMAGES_DIR, TEMP_BATCH_DIR, DATA_DIR):
    _directory.mkdir(parents=True, exist_ok=True)
