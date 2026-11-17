"""StructRAG maintenance commands.

  python -m backend.manage check              FAISS / mapping / PostgreSQL consistency report
  python -m backend.manage write-meta         record the configured embedding model for an existing index
  python -m backend.manage repair             embed PostgreSQL chunks that have no FAISS vector
  python -m backend.manage migrate-legacy     attach pre-StructRAG chunks to documents + relationships (no re-embedding)
  python -m backend.manage build-spatial      (re)build bounding-box layout relationships from stored boxes
  python -m backend.manage list               list documents
  python -m backend.manage runs               recent ingestion runs
  python -m backend.manage remove DOC --yes   remove a document from PostgreSQL and FAISS
  python -m backend.manage reindex DOC --yes  remove and re-ingest a document with the current pipeline

Nothing here runs automatically; destructive commands require --yes.
"""

import argparse
import json
import os
import sys
from collections import defaultdict

from backend import config
from backend import models as m
from backend import vector_store
from backend.models import Chunk, Document, IngestionRun, Relationship, SessionLocal, utcnow

logger = config.get_logger("structrag.manage")


def cmd_check(_args):
    session = SessionLocal()
    try:
        report = vector_store.diagnose(session)
        failed_runs = session.query(IngestionRun).filter(IngestionRun.status.notin_(["ingested", "duplicate"])) \
            .order_by(IngestionRun.id.desc()).limit(5).all()
        legacy = session.query(Chunk.id).filter(Chunk.document_id.is_(None)).count()
    finally:
        session.close()
    for check in report["checks"]:
        print(f"[{'OK ' if check['ok'] else 'FAIL'}] {check['check']}: {check['detail']}")
    if legacy:
        print(f"[INFO] {legacy} legacy chunks without a document record (run migrate-legacy)")
    for run in failed_runs:
        print(f"[INFO] ingestion run {run.id} {run.filename}: {run.status} {run.error or ''} stages={run.stages_json}")
    print("CONSISTENT" if report["ok"] else "INCONSISTENT")
    return 0 if report["ok"] else 1


def cmd_write_meta(_args):
    store = vector_store.load_from_disk() if config.FAISS_INDEX_PATH.exists() else None
    if store is None:
        print("No index to describe.")
        return 1
    print(json.dumps(vector_store.write_meta_for_existing(), indent=2))
    return 0


def cmd_repair(_args):
    from backend.embeddings import encode_passages

    session = SessionLocal()
    try:
        with vector_store.write_lock():
            store = vector_store.load_from_disk()
            missing = [row for row in session.query(Chunk).order_by(Chunk.id).all() if row.chunk_id not in store.position_of]
            if not missing:
                print("Nothing to repair.")
                return 0
            vectors = encode_passages([row.search_text or row.content for row in missing])
            total = vector_store.append_and_commit(vectors, [row.chunk_id for row in missing], lambda: None)
            print(f"Embedded {len(missing)} chunks; FAISS now has {total} vectors.")
            orphans = [c for c in store.mapping if c not in {r.chunk_id for r in session.query(Chunk.chunk_id)}]
            if orphans:
                print(f"{len(orphans)} FAISS ids have no PostgreSQL row (not removed automatically).")
        return 0
    finally:
        session.close()


def _legacy_edges(chunks, window):
    edges = []
    ordered = sorted(chunks, key=lambda c: c.chunk_index)
    for previous, current in zip(ordered, ordered[1:]):
        edges.append((previous.chunk_id, current.chunk_id, m.NEXT))
        edges.append((current.chunk_id, previous.chunk_id, m.PREVIOUS))
    for relationship_type, key in ((m.SAME_PAGE, lambda c: c.page_number),
                                   (m.SAME_SECTION, lambda c: (c.metadata_json or {}).get("section"))):
        groups = defaultdict(list)
        for chunk in ordered:
            if key(chunk) not in (None, ""):
                groups[key(chunk)].append(chunk.chunk_id)
        for members in groups.values():
            for i, source in enumerate(members):
                for target in members[i + 1:i + 1 + window]:
                    edges.append((source, target, relationship_type))
                    edges.append((target, source, relationship_type))
    return edges


def cmd_migrate_legacy(_args):
    from backend.ingestion import document_id_for, file_sha256, sha256_bytes

    session = SessionLocal()
    try:
        sources = [row[0] for row in session.query(Chunk.source_file).filter(Chunk.document_id.is_(None)).distinct()]
        if not sources:
            print("No legacy chunks.")
            return 0
        for source in sources:
            exists = os.path.exists(source)
            file_hash = file_sha256(source) if exists else sha256_bytes(source.encode("utf-8"))
            document = session.query(Document).filter(Document.file_hash == file_hash).first()
            if document is None:
                document = Document(document_id=document_id_for(file_hash), filename=os.path.basename(source),
                                    file_path=source, file_hash=file_hash, status="legacy",
                                    metadata_json={"legacy": True, "file_missing": not exists,
                                                   "migrated_at": utcnow().isoformat()})
                session.add(document)
                session.flush()
            chunks = session.query(Chunk).filter(Chunk.source_file == source, Chunk.document_id.is_(None)).all()
            for chunk in chunks:
                chunk.document_id = document.document_id
                if not chunk.section:
                    chunk.section = (chunk.metadata_json or {}).get("section")
            edges = _legacy_edges(chunks, config.RELATION_WINDOW)
            existing = {(r.source_element_id, r.target_element_id, r.relationship_type)
                        for r in session.query(Relationship).filter(Relationship.document_id == document.document_id)}
            new = [e for e in dict.fromkeys(edges) if e not in existing]
            session.add_all(Relationship(document_id=document.document_id, source_element_id=s,
                                         target_element_id=t, relationship_type=r, metadata_json={"legacy": True})
                            for s, t, r in new)
            print(f"{os.path.basename(source)}: {len(chunks)} chunks -> {document.document_id}, {len(new)} relationships")
        session.commit()
        return 0
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def cmd_build_spatial(_args):
    """(Re)build bounding-box layout relationships for every document from the
    stored element boxes. No PDF is re-read; existing spatial edges are replaced."""
    from backend.structural import build_spatial_relationships

    session = SessionLocal()
    try:
        rows = session.query(Chunk.chunk_id, Chunk.chunk_type, Chunk.page_number, Chunk.document_id,
                             Chunk.metadata_json).all()
        by_document = defaultdict(list)
        for row in rows:
            by_document[row.document_id].append({
                "chunk_id": row.chunk_id, "chunk_type": row.chunk_type, "page_number": row.page_number,
                "document": row.document_id, "bbox": (row.metadata_json or {}).get("bbox")})
        total = 0
        for document_id, elements in by_document.items():
            session.query(Relationship).filter(
                Relationship.document_id == document_id,
                Relationship.relationship_type.in_(m.SPATIAL_TYPES)).delete(synchronize_session=False)
            edges = build_spatial_relationships(elements)
            session.add_all(Relationship(document_id=document_id, source_element_id=s, target_element_id=t,
                                         relationship_type=r, metadata_json=meta) for s, t, r, meta in edges)
            total += len(edges)
            print(f"{document_id}: {len(edges)} spatial relationships from {len(elements)} elements")
        session.commit()
        print(f"Total: {total}")
        return 0
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def cmd_list(_args):
    session = SessionLocal()
    try:
        for document in session.query(Document).order_by(Document.id).all():
            count = session.query(Chunk.id).filter(Chunk.document_id == document.document_id).count()
            print(f"{document.document_id}  {document.status:<9} {count:>5} chunks  {document.filename}")
        return 0
    finally:
        session.close()


def cmd_runs(_args):
    session = SessionLocal()
    try:
        for run in session.query(IngestionRun).order_by(IngestionRun.id.desc()).limit(15).all():
            print(f"{run.id:>4} {run.started_at:%Y-%m-%d %H:%M} {run.status:<17} {run.filename} {run.error or ''}")
            print(f"      stages={run.stages_json}")
        return 0
    finally:
        session.close()


def _find_document(session, key):
    return session.query(Document).filter((Document.document_id == key) | (Document.filename == key)).first()


def remove_document(document_id):
    session = SessionLocal()
    try:
        with vector_store.write_lock():
            chunk_ids = [row[0] for row in session.query(Chunk.chunk_id).filter(Chunk.document_id == document_id)]
            session.query(Relationship).filter(
                Relationship.source_element_id.in_(chunk_ids) | Relationship.target_element_id.in_(chunk_ids)
            ).delete(synchronize_session=False)
            session.query(Chunk).filter(Chunk.document_id == document_id).delete(synchronize_session=False)
            session.query(Document).filter(Document.document_id == document_id).delete(synchronize_session=False)
            removed = vector_store.remove_chunk_ids(chunk_ids, session.commit)
        return len(chunk_ids), removed
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def cmd_remove(args):
    session = SessionLocal()
    try:
        document = _find_document(session, args.document)
    finally:
        session.close()
    if document is None:
        print(f"No document {args.document!r}")
        return 1
    if not args.yes:
        print(f"Would remove {document.document_id} ({document.filename}). Re-run with --yes to confirm.")
        return 1
    chunks, vectors = remove_document(document.document_id)
    print(f"Removed {document.filename}: {chunks} chunks, {vectors} vectors.")
    return 0


def cmd_reindex(args):
    from backend.ingestion import ingest_document

    session = SessionLocal()
    try:
        document = _find_document(session, args.document)
    finally:
        session.close()
    if document is None or not os.path.exists(document.file_path):
        print("Document or its source file not found.")
        return 1
    if not args.yes:
        print(f"Would remove and re-ingest {document.filename}. Re-run with --yes to confirm.")
        return 1
    remove_document(document.document_id)
    result = ingest_document(document.file_path, ocr_mode=args.ocr_mode)
    print(json.dumps({k: v for k, v in result.items() if k != "warnings"}, indent=2, default=str))
    return 0 if result["status"] == "ingested" else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, handler in (("check", cmd_check), ("write-meta", cmd_write_meta), ("repair", cmd_repair),
                          ("migrate-legacy", cmd_migrate_legacy), ("list", cmd_list), ("runs", cmd_runs),
                          ("build-spatial", cmd_build_spatial)):
        sub.add_parser(name).set_defaults(handler=handler)
    for name, handler in (("remove", cmd_remove), ("reindex", cmd_reindex)):
        command = sub.add_parser(name)
        command.add_argument("document", help="document_id or filename")
        command.add_argument("--yes", action="store_true")
        command.add_argument("--ocr-mode", default="Auto Detect")
        command.set_defaults(handler=handler)
    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
