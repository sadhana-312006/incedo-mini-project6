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
BATCH_PAGE_THRESHOLD = _int("BATCH_PAGE_THRESHOLD", 100)
BATCH_SIZE_PAGES = _int("BATCH_SIZE_PAGES", 25)
MAX_CHUNK_CHARS = _int("MAX_CHUNK_CHARS", 1500)
# SAME_PAGE / SAME_SECTION edges are only stored between elements at most this
# many positions apart, to keep the edge count linear in document size.
RELATION_WINDOW = _int("RELATION_WINDOW", 8)
MIN_IMAGE_SIDE_PX = _int("MIN_IMAGE_SIDE_PX", 32)
TABLE_ROW_CHUNKS = _bool("TABLE_ROW_CHUNKS", True)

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

# --- Context budget ----------------------------------------------------------
MAX_EVIDENCE_ITEMS = _int("MAX_EVIDENCE_ITEMS", 5)
MIN_EVIDENCE_ITEMS = _int("MIN_EVIDENCE_ITEMS", 3)
MAX_CONTEXT_CHARS = _int("MAX_CONTEXT_CHARS", 14000)
MAX_IMAGES = _int("MAX_IMAGES", 2)
MAX_TABLES = _int("MAX_TABLES", 3)
MAX_TABLE_CHARS = _int("MAX_TABLE_CHARS", 5000)
REDUNDANCY_THRESHOLD = _float("REDUNDANCY_THRESHOLD", 0.8)

LOG_LEVEL = _str("LOG_LEVEL", "INFO")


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
