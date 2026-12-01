"""Run benchmark commands in their own database and index, with the app's model settings.

`--bench` reads .env and changes only where data is stored: the database becomes
rag2_bench_db on the same server (created if missing) and the index, uploads and
images move to data/bench/. The answer model and its key stay those of .env, so
prompts are tested with the model the app uses. Nothing secret is written to disk.

Must run before any other backend module is imported.
"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BENCH_DATABASE = "rag2_bench_db"
BENCH_PATHS = {
    "FAISS_INDEX_PATH": "data/bench/faiss_index.bin",
    "MAPPING_PATH": "data/bench/chunk_mapping.npy",
    "INDEX_META_PATH": "data/bench/faiss_index.bin.meta.json",
    "UPLOAD_DIR": "data/bench/uploads",
    "EXTRACTED_IMAGES_DIR": "data/bench/images",
    "TEMP_BATCH_DIR": "data/bench/tmp",
}


def bench_settings(database_url):
    """Environment variables of the benchmark for an application DATABASE_URL."""
    from sqlalchemy.engine import make_url

    if not database_url:
        raise RuntimeError("DATABASE_URL is not set in .env")
    url = make_url(database_url)
    if url.database == BENCH_DATABASE:
        raise RuntimeError(f"The application itself uses {BENCH_DATABASE}; refusing to run the benchmark in it.")
    return {"DATABASE_URL": url.set(database=BENCH_DATABASE).render_as_string(hide_password=False), **BENCH_PATHS}


def ensure_database(database_url):
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    url = make_url(database_url)
    engine = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as connection:
            found = connection.execute(text("SELECT 1 FROM pg_database WHERE datname = :name"),
                                       {"name": url.database}).first()
            if not found:
                connection.execute(text(f'CREATE DATABASE "{url.database}"'))
                print(f"[bench] created database {url.database}", flush=True)
    finally:
        engine.dispose()


def activate():
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env", override=False)
    settings = bench_settings(os.environ.get("DATABASE_URL"))
    ensure_database(settings["DATABASE_URL"])
    os.environ.update(settings)
    os.environ["LOG_LEVEL"] = "WARNING"
