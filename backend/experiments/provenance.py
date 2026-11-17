"""Run provenance: everything needed to reproduce or audit a run.

The manifest records the resolved settings of every system, the full
configuration (secrets masked), model identities (Hugging Face snapshot
revisions, Ollama digests), library versions, hardware, dataset hash and a
SHA-256 of every source file (git is not available in this environment).
"""

import hashlib
import importlib.metadata
import json
import os
import platform
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from backend import config


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def code_hashes():
    # Hash the code actually imported (independent of PROJECT_ROOT overrides).
    package = Path(__file__).resolve().parents[1]
    return {str(p.relative_to(package.parent)).replace("\\", "/"): sha256_file(p)
            for p in sorted(package.rglob("*.py"))}


def config_snapshot():
    snapshot = {}
    for name in dir(config):
        if name.isupper():
            value = getattr(config, name)
            snapshot[name] = str(value) if not isinstance(value, (int, float, bool, str, type(None))) else value
    if snapshot.get("DATABASE_URL"):
        snapshot["DATABASE_URL"] = re.sub(r"//([^:/]+):[^@]+@", r"//\1:***@", snapshot["DATABASE_URL"])
    if snapshot.get("LLM_API_KEY"):
        snapshot["LLM_API_KEY"] = "***"
    return snapshot


def hf_revision(repo_id):
    try:
        from huggingface_hub import try_to_load_from_cache

        path = try_to_load_from_cache(repo_id, "config.json")
        if isinstance(path, str):
            match = re.search(r"snapshots[\\/]+([0-9a-f]+)", path)
            return match.group(1) if match else None
    except Exception:
        return None
    return None


def ollama_digests():
    try:
        from backend.llm import get_client

        models = get_client().list()
        entries = models.get("models", []) if isinstance(models, dict) else getattr(models, "models", [])
        result = {}
        for entry in entries:
            name = entry.get("model") or entry.get("name") if isinstance(entry, dict) else getattr(entry, "model", None)
            digest = entry.get("digest") if isinstance(entry, dict) else getattr(entry, "digest", None)
            if name:
                result[name] = digest
        return result
    except Exception as error:
        return {"error": str(error)}


def hardware():
    info = {"platform": platform.platform(), "processor": platform.processor(), "cpu_count": os.cpu_count(),
            "python": sys.version.split()[0]}
    try:
        import psutil

        info["ram_gb"] = round(psutil.virtual_memory().total / 2**30, 1)
    except Exception:
        pass
    try:
        import torch

        info["cuda"] = torch.cuda.is_available()
    except Exception:
        pass
    return info


def library_versions():
    wanted = ["docling", "faiss-cpu", "sentence-transformers", "transformers", "torch", "SQLAlchemy",
              "PyMuPDF", "ollama", "numpy", "fastapi"]
    versions = {}
    for name in wanted:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def build_manifest(run_id, command, dataset_path, systems, stages, extra=None):
    from backend.experiments.metrics import tokenizer_name

    manifest = {
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "command": command,
        "stages": stages,
        "dataset": {"path": str(dataset_path), "sha256": sha256_file(dataset_path)},
        "systems": [{"name": s.name, "group": s.group, "description": s.description, "kind": s.kind,
                     "flat_mode": s.flat_mode, "top_k": s.top_k, "index_variant": s.index_variant,
                     "settings": s.settings().to_dict() if s.kind == "structrag" else None,
                     "settings_diff_from_full": s.settings().diff_from_default() if s.kind == "structrag" else None}
                    for s in systems],
        "models": {
            "embedding": {"name": config.EMBEDDING_MODEL, "revision": hf_revision(config.EMBEDDING_MODEL),
                          "passage_prefix": config.EMBEDDING_PASSAGE_PREFIX,
                          "query_prefix": config.EMBEDDING_QUERY_PREFIX},
            "reranker": {"name": config.RERANKER_MODEL, "revision": hf_revision(config.RERANKER_MODEL)},
            "generator": {"name": config.GENERATION_MODEL, "num_ctx": config.LLM_NUM_CTX,
                          "temperature": config.LLM_TEMPERATURE, "provider": config.LLM_PROVIDER,
                          "base_url": config.LLM_BASE_URL or config.LLM_HOST,
                          "prompt_override": config.PROMPT_OVERRIDE or None,
                          "images": config.GENERATION_SUPPORTS_IMAGES, "max_images": config.MAX_IMAGES},
            "judge": {"name": config.JUDGE_MODEL},
            "vision": {"name": config.VISION_MODEL, "enabled": config.ENABLE_IMAGE_DESCRIPTION},
            "ollama_digests": ollama_digests(),
            "token_counter": tokenizer_name(),
        },
        "config": config_snapshot(),
        "libraries": library_versions(),
        "hardware": hardware(),
        "code_sha256": code_hashes(),
    }
    manifest.update(extra or {})
    return manifest


def write_json(path, data):
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, default=str)
    os.replace(tmp, path)
