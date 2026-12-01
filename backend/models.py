from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, Column, DateTime, Float, ForeignKey,
                        Index, Integer, LargeBinary, String, Text,
                        UniqueConstraint, create_engine, inspect, text)
from sqlalchemy.orm import declarative_base, sessionmaker

from backend import config
from backend.element_types import *  # noqa: F401,F403  (re-exported type names)

engine = create_engine(config.require_database_url(), pool_pre_ping=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def utcnow():
    return datetime.now(timezone.utc)


class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    document_id = Column(String, unique=True, nullable=False)
    filename = Column(String, nullable=False)
    file_path = Column(Text, nullable=False)
    file_hash = Column(String(64), unique=True, nullable=False)
    status = Column(String, nullable=False, default="completed")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    metadata_json = Column(JSON, nullable=True)


class Chunk(Base):
    __tablename__ = "chunks"
    id = Column(Integer, primary_key=True, index=True)
    chunk_id = Column(String, unique=True, nullable=False)
    document_id = Column(String, ForeignKey("documents.document_id"), nullable=True, index=True)
    source_file = Column(String, nullable=False)
    page_number = Column(Integer, nullable=True)
    chunk_index = Column(Integer, nullable=False)
    chunk_type = Column(String, nullable=False)
    section = Column(Text, nullable=True)
    content = Column(Text, nullable=False)
    # Contextualised text used for embeddings, BM25 and reranking.
    search_text = Column(Text, nullable=True)
    title = Column(Text, nullable=True)
    metadata_json = Column(JSON, nullable=True)
    image_path = Column(Text, nullable=True)


class Relationship(Base):
    __tablename__ = "relationships"
    id = Column(Integer, primary_key=True)
    document_id = Column(String, nullable=True, index=True)
    source_element_id = Column(String, ForeignKey("chunks.chunk_id", ondelete="CASCADE"), nullable=False)
    target_element_id = Column(String, ForeignKey("chunks.chunk_id", ondelete="CASCADE"), nullable=False)
    relationship_type = Column(String, nullable=False)
    metadata_json = Column(JSON, nullable=True)

    __table_args__ = (
        UniqueConstraint("source_element_id", "target_element_id", "relationship_type", name="uq_relationship"),
        Index("ix_relationship_source_type", "source_element_id", "relationship_type"),
    )


class IngestionRun(Base):
    """One row per ingestion attempt, committed independently of the document
    transaction so that failures can be diagnosed afterwards."""

    __tablename__ = "ingestion_runs"
    id = Column(Integer, primary_key=True)
    document_id = Column(String, nullable=True)
    filename = Column(String, nullable=False)
    file_hash = Column(String(64), nullable=True)
    status = Column(String, nullable=False)
    stages_json = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow)
    finished_at = Column(DateTime(timezone=True), nullable=True)


class QueryLog(Base):
    """One row per question answered (or blocked) by the live API: the basis of
    the monitoring page. The question is stored with personal data redacted."""

    __tablename__ = "query_logs"
    id = Column(Integer, primary_key=True)
    request_id = Column(String(40), unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    endpoint = Column(String(40), nullable=True)
    client = Column(String(64), nullable=True)
    query = Column(Text, nullable=False)
    scope_json = Column(JSON, nullable=True)
    question_type = Column(String(20), nullable=True)
    prompt_id = Column(String(40), nullable=True)
    prompt_source = Column(String(20), nullable=True)
    model = Column(String(120), nullable=True)
    cache = Column(String(12), nullable=True)          # miss | exact | semantic | off
    blocked = Column(Boolean, default=False)
    insufficient = Column(Boolean, default=False)
    guard_json = Column(JSON, nullable=True)
    evidence_ids = Column(JSON, nullable=True)
    citations_json = Column(JSON, nullable=True)
    grounding_ratio = Column(Float, nullable=True)
    unsupported_count = Column(Integer, nullable=True)
    timings_json = Column(JSON, nullable=True)
    total_seconds = Column(Float, nullable=True)
    prompt_tokens = Column(Integer, nullable=True)
    answer_tokens = Column(Integer, nullable=True)
    error = Column(Text, nullable=True)
    feedback = Column(Integer, nullable=True)          # -1, 0 or 1
    feedback_comment = Column(Text, nullable=True)


class EvaluationRecord(Base):
    """Background answer evaluations (previously an in-memory dict)."""

    __tablename__ = "evaluations"
    id = Column(Integer, primary_key=True)
    evaluation_id = Column(String(40), unique=True, nullable=False)
    request_id = Column(String(40), nullable=True)
    status = Column(String(20), nullable=False)
    result_json = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class AnswerCache(Base):
    """Cached answers. A row is valid only for the index version it was made with."""

    __tablename__ = "answer_cache"
    id = Column(Integer, primary_key=True)
    cache_key = Column(String(64), unique=True, nullable=False)
    query_norm = Column(Text, nullable=False)
    scope_key = Column(String(64), nullable=False, index=True)
    index_version = Column(String(64), nullable=False, index=True)
    prompt_id = Column(String(40), nullable=True)
    model = Column(String(120), nullable=True)
    guard_key = Column(String(32), nullable=True)
    identifiers_json = Column(JSON, nullable=True)
    embedding = Column(LargeBinary, nullable=True)     # float32 query vector
    response_json = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    hits = Column(Integer, default=0)
    last_hit_at = Column(DateTime(timezone=True), nullable=True)


# Columns added to `chunks` after the original schema. create_all() does not
# alter existing tables, so they are added here without touching data.
_CHUNK_COLUMN_MIGRATIONS = {
    "document_id": "VARCHAR",
    "section": "TEXT",
    "search_text": "TEXT",
}


def init_db():
    Base.metadata.create_all(bind=engine)
    existing = {column["name"] for column in inspect(engine).get_columns("chunks")}
    with engine.begin() as connection:
        for column, sql_type in _CHUNK_COLUMN_MIGRATIONS.items():
            if column not in existing:
                connection.execute(text(f"ALTER TABLE chunks ADD COLUMN {column} {sql_type}"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_chunks_document_id ON chunks (document_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_chunks_source_file ON chunks (source_file)"))


init_db()
