import re
import threading

import fitz

from .db import connect, remove_chunks


def split_text(text, limit=900):
    """Page-local chunks; keep paragraphs together and overlap long paragraphs."""
    text = re.sub(r"[ \t]+", " ", text).strip()
    if not text:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, pending = [], ""
    for paragraph in paragraphs:
        if len(paragraph) > limit:
            if pending:
                chunks.append(pending)
                pending = ""
            start = 0
            while start < len(paragraph):
                end = min(start + limit, len(paragraph))
                if end < len(paragraph):
                    boundary = paragraph.rfind(" ", start + limit // 2, end)
                    if boundary > start:
                        end = boundary
                chunks.append(paragraph[start:end].strip())
                start = max(start + 1, end - 120) if end < len(paragraph) else len(paragraph)
        elif len(pending) + len(paragraph) + 2 > limit:
            chunks.append(pending)
            pending = paragraph
        else:
            pending = (pending + "\n\n" + paragraph).strip()
    if pending:
        chunks.append(pending)
    return chunks


def extract_pages(path):
    with fitz.open(path) as pdf:
        for number, page in enumerate(pdf, 1):
            tables = []
            try:
                for table in page.find_tables():
                    rows = table.extract()
                    table_text = "\n".join(" | ".join(str(cell or "").strip() for cell in row) for row in rows)
                    if table_text.strip(" |\n"):
                        tables.append((table.bbox, table_text))
            except Exception:
                pass  # Table detection is best-effort; page text is still indexed.
            blocks = []
            for b in page.get_text("blocks"):
                if len(b) < 5 or not b[4].strip():
                    continue
                # Do not split a detected table across ordinary text blocks.
                rect = fitz.Rect(b[:4])
                if any(rect.intersects(fitz.Rect(box)) for box, _ in tables):
                    continue
                blocks.append(b[4].strip())
            text = "\n\n".join(blocks)
            if not text.strip() and not tables:
                import pytesseract
                from PIL import Image
                import io
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                text = pytesseract.image_to_string(Image.open(io.BytesIO(pix.tobytes("png"))))
            # Clause boundaries matter more than a fixed token count: a cited clause
            # must not silently absorb its adjacent (possibly amended) clause.
            sections = re.split(r"(?=(?<![\w.])\d+(?:\.\d+){1,4}\s+(?!metres?\b|millimetres?\b|mm\b|km\b|percent\b|days?\b))", text, flags=re.I)
            yield number, [(chunk, 0) for section in sections
                           for chunk in split_text(section, limit=6000 if re.match(r"^\d+(?:\.\d+){1,4}\s+", section) else 900)] + [(t, 1) for _, t in tables]


def index_document(doc_id):
    with connect() as db:
        doc = db.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        if doc is None or not doc["active"]:
            return
        db.execute("UPDATE documents SET status='processing',error=NULL WHERE id=?", (doc_id,))
    try:
        pages = list(extract_pages(doc["path"]))
        if not any(parts for _, parts in pages):
            raise ValueError("No readable text on any page, including OCR")
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT active FROM documents WHERE id=?", (doc_id,)).fetchone()[0]:
                db.rollback()
                return
            remove_chunks(db, doc_id)
            for page, parts in pages:
                for text, is_table in parts:
                    section = next(iter(re.findall(r"\b\d+(?:\.\d+){1,4}\b", text)), None)
                    cur = db.execute("INSERT INTO chunks(document_id,page,text,section,is_table) VALUES (?,?,?,?,?)",
                                     (doc_id, page, text, section, is_table))
                    db.execute("INSERT INTO chunks_fts(rowid,text) VALUES (?,?)", (cur.lastrowid, text))
            db.execute("UPDATE documents SET status='ready' WHERE id=?", (doc_id,))
            db.commit()
    except Exception as exc:
        with connect() as db:
            db.execute("UPDATE documents SET status='failed',error=? WHERE id=?", (str(exc)[:500], doc_id))


def start_index(doc_id):
    threading.Thread(target=index_document, args=(doc_id,), daemon=True).start()


def resume_pending():
    with connect() as db:
        ids = [r[0] for r in db.execute("SELECT id FROM documents WHERE active=1 AND status IN ('queued','processing')")]
    for doc_id in ids:
        start_index(doc_id)
