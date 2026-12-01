"""Test configuration.

Tests never touch the real database or index: DATABASE_URL is replaced by
TEST_DATABASE_URL (default: rag2_test_db) and all index/upload/image paths
point into a temporary directory. Environment variables are set before any
backend module is imported, and take precedence over .env.
"""

import io
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

TMP = Path(tempfile.mkdtemp(prefix="structrag_tests_"))


def _test_database_url():
    """TEST_DATABASE_URL if set; otherwise the DATABASE_URL of the local .env with the
    database name replaced by rag2_test_db (credentials stay in .env, never in code)."""
    if os.environ.get("TEST_DATABASE_URL"):
        return os.environ["TEST_DATABASE_URL"]
    from dotenv import dotenv_values

    env = dotenv_values(PROJECT_ROOT / ".env")
    if env.get("TEST_DATABASE_URL"):
        return env["TEST_DATABASE_URL"]
    base = os.environ.get("DATABASE_URL") or env.get("DATABASE_URL")
    if not base:
        raise RuntimeError("Set TEST_DATABASE_URL (or DATABASE_URL in .env) to run the tests.")
    return base.rsplit("/", 1)[0] + "/rag2_test_db"


TEST_DATABASE_URL = _test_database_url()
if "test" not in TEST_DATABASE_URL.rsplit("/", 1)[-1]:
    raise RuntimeError("Refusing to run tests against a database whose name does not contain 'test'.")

os.environ.update({
    "DATABASE_URL": TEST_DATABASE_URL,
    "FAISS_INDEX_PATH": str(TMP / "faiss.bin"),
    "MAPPING_PATH": str(TMP / "mapping.npy"),
    "UPLOAD_DIR": str(TMP / "uploads"),
    "EXTRACTED_IMAGES_DIR": str(TMP / "images"),
    "TEMP_BATCH_DIR": str(TMP / "batches"),
    "DATA_DIR": str(TMP / "data"),
    "ENABLE_IMAGE_DESCRIPTION": os.environ.get("TEST_ENABLE_IMAGE_DESCRIPTION", "false"),
    "LOG_LEVEL": "WARNING",
    "WARMUP": "false",
    # Guardrails run on rules and the lexical grounding fallback in tests (no model
    # downloads); the cache is off so existing tests see fresh pipeline runs.
    "GUARD_INJECTION_MODEL": "none",
    "GROUNDING_MODEL": "none",
    "GUARD_SAFETY_MODEL": "none",
    "CACHE_ENABLED": "false",
    "SCAN_DOCUMENTS": "true",
    "API_KEYS": "",
    "RATE_LIMIT_PER_MINUTE": "100000",
    "ASK_RATE_LIMIT_PER_MINUTE": "100000",
    "PROMPT_SELECTION_PATH": str(TMP / "data" / "prompts" / "selection.json"),
})

REAL_PDF = PROJECT_ROOT / "uploads" / "securegeocrypt (4).pdf"


def _database_available():
    try:
        from sqlalchemy import create_engine, text

        with create_engine(TEST_DATABASE_URL).connect() as connection:
            connection.execute(text("select 1"))
        return True
    except Exception:
        return False


DB_AVAILABLE = _database_available()


def pytest_collection_modifyitems(config, items):
    if DB_AVAILABLE:
        return
    skip = pytest.mark.skip(reason=f"test database not reachable: {TEST_DATABASE_URL}")
    for item in items:
        if item.get_closest_marker("integration"):
            item.add_marker(skip)


def pytest_configure(config):
    config.addinivalue_line("markers", "integration: needs PostgreSQL, models and Docling (slow)")


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(TMP, ignore_errors=True)


@pytest.fixture(scope="session")
def fresh_db():
    """Empty test schema (test database only)."""
    from backend import models

    models.Base.metadata.drop_all(bind=models.engine)
    models.init_db()
    for path in (TMP / "faiss.bin", TMP / "mapping.npy", TMP / "faiss.bin.meta.json"):
        path.unlink(missing_ok=True)
    return models


# --- Synthetic PDFs ------------------------------------------------------------------

def _figure_png():
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (480, 260), "white")
    draw = ImageDraw.Draw(image)
    for x, label in ((20, "SENSOR"), (180, "CONTROLLER"), (340, "PUMP MOTOR")):
        draw.rectangle([x, 90, x + 120, 170], outline="black", width=3)
        draw.text((x + 18, 122), label, fill="black")
    draw.line([140, 130, 180, 130], fill="black", width=3)
    draw.line([300, 130, 340, 130], fill="black", width=3)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _write_manual(path, model="PX-200"):
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    y = 60

    def text(content, size=11, bold=False, gap=8, width=480):
        nonlocal y
        rect = fitz.Rect(60, y, 60 + width, y + 400)
        font = "hebo" if bold else "helv"
        used = page.insert_textbox(rect, content, fontsize=size, fontname=font)
        lines = max(1, int(len(content) * size * 0.5 / width) + 1)
        y += lines * (size + 4) + gap

    text(f"{model} Industrial Water Pump Service Manual", 18, True, 14)
    text("1. Introduction", 14, True)
    text(f"The {model} is a centrifugal water pump for industrial cooling circuits. "
         "This manual describes installation, specifications and troubleshooting. "
         "The controller architecture is shown in Figure 1 and the ratings are listed in Table 1.")
    text("2. Specifications", 14, True)
    text("Table 1. Performance ratings of the pump models", 10, True)
    rows = [("Model", "Max flow (L/min)", "Power (kW)"), ("PX-100", "120", "1.5"),
            (model, "240", "3.0"), ("PX-300", "410", "5.5")]
    top = y
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            rect = fitz.Rect(60 + c * 160, top + r * 22, 60 + (c + 1) * 160, top + (r + 1) * 22)
            page.draw_rect(rect, color=(0, 0, 0), width=0.8)
            page.insert_textbox(rect + (4, 5, -4, 0), value, fontsize=10, fontname="hebo" if r == 0 else "helv")
    y = top + len(rows) * 22 + 20
    text("3. Controller Architecture", 14, True)
    page.insert_image(fitz.Rect(90, y, 450, y + 195), stream=_figure_png())
    y += 205
    text("Figure 1. Block diagram of the pump controller", 10)
    text("The sensor reports pressure to the controller, which regulates the speed of the pump motor.")

    page = doc.new_page()
    y = 60
    text("4. Maintenance", 14, True)
    text("To maintain the strainer, remove it every 500 operating hours and rinse it under clean running water. "
         "Inspect the seal for cracks and replace it if it is worn.")
    text("5. Troubleshooting", 14, True)
    text("Error code E-1047 indicates that the impeller is blocked. Switch off the supply, open the housing "
         "and remove the obstruction before restarting.")
    text("Error code E-2210 indicates overheating of the motor windings. Allow the motor to cool for 30 minutes.")
    doc.save(str(path))
    doc.close()


def _write_scanned(source, path):
    import fitz

    with fitz.open(str(source)) as original, fitz.open() as scanned:
        for page in original:
            pixmap = page.get_pixmap(dpi=150)
            new_page = scanned.new_page(width=page.rect.width, height=page.rect.height)
            new_page.insert_image(new_page.rect, pixmap=pixmap)
        scanned.save(str(path))


def _write_empty(path):
    import fitz

    with fitz.open() as doc:
        doc.new_page()
        doc.save(str(path))


@pytest.fixture(scope="session")
def pdfs():
    folder = TMP / "pdfs"
    folder.mkdir(parents=True, exist_ok=True)
    files = {
        "manual": folder / "px200_manual.pdf",
        "other": folder / "hx900_manual.pdf",
        "scanned": folder / "scanned_manual.pdf",
        "empty": folder / "empty.pdf",
        "invalid": folder / "invalid.pdf",
    }
    _write_manual(files["manual"])
    _write_manual(files["other"], model="HX-900")
    _write_scanned(files["manual"], files["scanned"])
    _write_empty(files["empty"])
    files["invalid"].write_bytes(b"this is not a pdf at all")
    return files


@pytest.fixture(scope="session")
def ingested(fresh_db, pdfs):
    """Ingest the synthetic manuals and a copy of the real paper once."""
    from backend.ingestion import ingest_document

    results = {"manual": ingest_document(str(pdfs["manual"])), "other": ingest_document(str(pdfs["other"]))}
    if REAL_PDF.exists():
        copy = TMP / "pdfs" / "securegeocrypt.pdf"
        shutil.copy(REAL_PDF, copy)
        results["paper"] = ingest_document(str(copy))
    return results
