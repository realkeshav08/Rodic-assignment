import hashlib
import json
import os
import re
import uuid
from contextlib import asynccontextmanager
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

import fitz
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .db import connect, data_dir, init, remove_chunks
from .indexer import resume_pending, start_index
from .retrieval import answer, answer_lines, contextualize, plan_answer, search
from .security import can_see, create_session, current_user, require_admin, verify_password


@asynccontextmanager
async def lifespan(app):
    init()
    if os.getenv("DEMO_SEED", "1") == "1":
        from .seed import seed
        seed()
    resume_pending()
    yield


app = FastAPI(title="Roadwise | Project document assistant", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=Path(__file__).parent.parent / "static"), name="static")


@app.middleware("http")
async def same_origin(request: Request, call_next):
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "Cross-origin request refused"}, status_code=403)
    return await call_next(request)


class Login(BaseModel):
    username: str
    password: str


@app.get("/")
def home():
    return FileResponse(Path(__file__).parent.parent / "static" / "index.html")


@app.post("/api/login")
def login(body: Login):
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE username=?", (body.username,)).fetchone()
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(401, "Invalid credentials")
    response = JSONResponse({"username": user["username"], "role": user["role"], "packages": json.loads(user["packages"])})
    response.set_cookie("session", create_session(user["id"]), httponly=True, samesite="strict", secure=os.getenv("COOKIE_SECURE") == "1", max_age=43200)
    return response


@app.post("/api/logout")
def logout(request: Request):
    token = request.cookies.get("session", "")
    with connect() as db:
        db.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))
    response = JSONResponse({"ok": True})
    response.delete_cookie("session")
    return response


@app.get("/api/me")
def me(user=Depends(current_user)):
    return {"username": user["username"], "role": user["role"], "packages": json.loads(user["packages"])}


def visible_document(db, doc_id, user):
    doc = db.execute("SELECT * FROM documents WHERE id=? AND active=1 AND status='ready'", (doc_id,)).fetchone()
    if not doc or not can_see(user, doc):
        raise HTTPException(404, "Document not found")
    return doc


@app.get("/api/documents")
def documents(user=Depends(current_user)):
    with connect() as db:
        docs = db.execute("SELECT * FROM documents WHERE active=1 ORDER BY created_at DESC,id DESC").fetchall()
    return [{k: r[k] for k in ("id", "logical_id", "version", "title", "kind", "issue_date", "effective_date", "package", "amends_logical_id", "amends_clause", "status", "error")}
            for r in docs if can_see(user, r)]


class PackageAssignment(BaseModel):
    packages: list[str]


@app.get("/api/users")
def users(user=Depends(current_user)):
    require_admin(user)
    with connect() as db:
        return [{"id": r["id"], "username": r["username"], "role": r["role"], "packages": json.loads(r["packages"])}
                for r in db.execute("SELECT id,username,role,packages FROM users ORDER BY username")]


@app.patch("/api/users/{user_id}/packages")
def assign_packages(user_id: int, body: PackageAssignment, user=Depends(current_user)):
    require_admin(user)
    packages = list(dict.fromkeys(package.strip() for package in body.packages))
    if len(packages) > 50 or any(not re.fullmatch(r"[A-Za-z0-9_-]{2,32}", package) for package in packages):
        raise HTTPException(400, "Use up to 50 valid package IDs")
    with connect() as db:
        engineer = db.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
        if not engineer or engineer["role"] != "engineer":
            raise HTTPException(404, "Engineer not found")
        db.execute("UPDATE users SET packages=? WHERE id=?", (json.dumps(packages), user_id))
    return {"id": user_id, "packages": packages}


@app.post("/api/documents")
async def upload(title: str = Form(...), logical_id: str = Form(...), kind: str = Form(...),
                 issue_date: date = Form(...), effective_date: date = Form(...), package: str = Form(...),
                 amends_logical_id: str = Form(""), amends_clause: str = Form(""),
                 file: UploadFile = File(...), user=Depends(current_user)):
    require_admin(user)
    if kind not in ("contract", "specification", "manual", "circular", "minutes", "other"):
        raise HTTPException(400, "Invalid document type")
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,64}", logical_id):
        raise HTTPException(400, "Logical ID: 2–64 letters, numbers, - or _")
    if not re.fullmatch(r"all|[A-Za-z0-9_-]{2,32}", package):
        raise HTTPException(400, "Invalid package")
    if kind == "circular" and (not amends_logical_id or not re.fullmatch(r"\d+(?:\.\d+){1,4}", amends_clause)):
        raise HTTPException(400, "Circular must name the amended document ID and clause")
    if not title.strip() or len(title) > 150:
        raise HTTPException(400, "Title required (up to 150 characters)")
    path = data_dir() / "uploads" / (uuid.uuid4().hex + ".pdf")
    size = 0
    try:
        with path.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > 25 * 1024 * 1024:
                    raise HTTPException(413, "PDF limit is 25 MB")
                out.write(chunk)
        if not size or path.read_bytes()[:5] != b"%PDF-":
            raise HTTPException(400, "A valid PDF is required")
        with fitz.open(path) as pdf:
            if pdf.page_count < 1:
                raise HTTPException(400, "Empty PDF")
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT id,version FROM documents WHERE logical_id=? AND active=1", (logical_id,)).fetchone()
            version = old["version"] + 1 if old else 1
            if old:
                remove_chunks(db, old["id"])
                db.execute("UPDATE documents SET active=0 WHERE id=?", (old["id"],))
            cur = db.execute("""INSERT INTO documents
             (logical_id,version,title,kind,issue_date,effective_date,package,amends_logical_id,amends_clause,path,status)
             VALUES (?,?,?,?,?,?,?,?,?,?, 'queued')""", (logical_id, version, title.strip(), kind, str(issue_date), str(effective_date),
                                                    package, amends_logical_id or None, amends_clause or None, str(path)))
            doc_id = cur.lastrowid
            db.commit()
        start_index(doc_id)
        return {"id": doc_id, "version": version, "status": "queued"}
    except Exception:
        path.unlink(missing_ok=True)
        raise


@app.get("/api/documents/{doc_id}/pdf")
def pdf(doc_id: int, user=Depends(current_user)):
    with connect() as db:
        doc = visible_document(db, doc_id, user)
    return FileResponse(doc["path"], media_type="application/pdf", headers={"Cache-Control": "no-store"})


@app.get("/api/documents/{doc_id}/page/{page}/image")
def page_image(doc_id: int, page: int, user=Depends(current_user)):
    with connect() as db:
        doc = visible_document(db, doc_id, user)
    with fitz.open(doc["path"]) as pdf:
        if page < 1 or page > len(pdf):
            raise HTTPException(404, "Page not found")
        pix = pdf[page - 1].get_pixmap(matrix=fitz.Matrix(1.6, 1.6), alpha=False)
    return Response(pix.tobytes("png"), media_type="image/png", headers={"Cache-Control": "no-store"})


@app.get("/api/passages/{chunk_id}")
def passage(chunk_id: int, user=Depends(current_user)):
    with connect() as db:
        row = db.execute("SELECT * FROM chunks WHERE id=?", (chunk_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Passage not found")
        doc = visible_document(db, row["document_id"], user)
    with fitz.open(doc["path"]) as pdf:
        page = pdf[row["page"] - 1]
        width, height = page.rect.width, page.rect.height
        # Match the retrieved passage as a sequence of words, rather than
        # highlighting every repeated keyword elsewhere on the page.
        page_words = [(word[4], fitz.Rect(word[:4])) for word in page.get_text("words")]
        if not page_words:
            import io
            import pytesseract
            from PIL import Image
import utils.transport
import utils.session
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            ocr = pytesseract.image_to_data(Image.open(io.BytesIO(pix.tobytes("png"))), output_type=pytesseract.Output.DICT)
            page_words = []
            for i, word in enumerate(ocr["text"]):
                if word.strip():
                    page_words.append((word, fitz.Rect(ocr["left"][i] / 2, ocr["top"][i] / 2,
                                                        (ocr["left"][i] + ocr["width"][i]) / 2,
                                                        (ocr["top"][i] + ocr["height"][i]) / 2)))
        normalized = lambda word: re.sub(r"\W", "", word, flags=re.UNICODE).lower()
        passage_words = [normalized(word) for word in row["text"].split() if normalized(word)]
        visible_words = [normalized(word) for word, _ in page_words]
        matcher = SequenceMatcher(None, passage_words, visible_words, autojunk=False)
        blocks = [block for block in matcher.get_matching_blocks() if block.size >= 2]
        rects = [page_words[i][1] for block in blocks for i in range(block.b, block.b + block.size)][:120]
    return {"id": chunk_id, "document_id": doc["id"], "title": doc["title"], "page": row["page"],
            "text": row["text"], "is_table": bool(row["is_table"]),
            "boxes": [[round(r.x0 / width, 4), round(r.y0 / height, 4), round((r.x1-r.x0) / width, 4), round((r.y1-r.y0) / height, 4)] for r in rects]}


class Query(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    conversation_id: int | None = None
    as_on: date | None = None


def prepare_query(body, user):
    previous = None
    with connect() as db:
        if body.conversation_id is not None:
            convo = db.execute("SELECT id FROM conversations WHERE id=? AND user_id=?", (body.conversation_id, user["id"])).fetchone()
            if not convo:
                raise HTTPException(404, "Conversation not found")
            history = db.execute("SELECT content FROM messages WHERE conversation_id=? AND role='user' ORDER BY id DESC LIMIT 12", (body.conversation_id,)).fetchall()
            for turn in reversed(history):
                previous = contextualize(turn["content"], previous)
    question = contextualize(body.question, previous)
    sources = search(user, question, str(body.as_on) if body.as_on else None)
    return question, sources


def public_sources(sources):
    return [{"id": s["id"], "document_id": s["document_id"], "title": s["title"], "page": s["page"],
             "text": s["text"], "kind": s["kind"], "is_table": bool(s["is_table"])} for s in sources]


def persist_query(body, user, text, used):
    with connect() as db:
        if body.conversation_id is None:
            conversation_id = db.execute("INSERT INTO conversations(user_id) VALUES (?)", (user["id"],)).lastrowid
        else:
            conversation_id = body.conversation_id
        db.execute("INSERT INTO messages(conversation_id,role,content) VALUES (?,'user',?)", (conversation_id, body.question))
        message_id = db.execute("INSERT INTO messages(conversation_id,role,content,sources) VALUES (?,'assistant',?,?)",
                                (conversation_id, text, json.dumps([s["id"] for s in used]))).lastrowid
    return conversation_id, message_id


def run_query(body, user):
    question, sources = prepare_query(body, user)
    text, used, model = answer(question, sources, include_model=True)
    conversation_id, message_id = persist_query(body, user, text, used)
    return {"answer": text, "sources": public_sources(sources), "used_ids": [s["id"] for s in used],
            "conversation_id": conversation_id, "message_id": message_id, "model": model}


@app.post("/api/chat")
def chat(body: Query, user=Depends(current_user)):
    try:
        return run_query(body, user)
    except ValueError:
        raise HTTPException(400, "Invalid as-on date")


@app.post("/api/chat/stream")
def chat_stream(body: Query, user=Depends(current_user)):
    try:
        question, sources = prepare_query(body, user)
    except ValueError:
        raise HTTPException(400, "Invalid as-on date")

    def events():
        yield "data: " + json.dumps({"type": "status", "text": "Selecting evidence from permitted documents…"}) + "\n\n"
        plan = plan_answer(question, sources)
        used = plan["selected"]
        yield "data: " + json.dumps({"type": "sources", "sources": public_sources(sources),
                                       "used_ids": [s["id"] for s in used]}) + "\n\n"
        parts = []
        for line in answer_lines(plan, question):
            parts.append(line)
            yield "data: " + json.dumps({"type": "delta", "text": line + "\n\n"}) + "\n\n"
        conversation_id, message_id = persist_query(body, user, "\n\n".join(parts), used)
        yield "data: " + json.dumps({"type": "done", "conversation_id": conversation_id,
                                       "message_id": message_id, "model": plan["model"]}) + "\n\n"
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


class Rating(BaseModel):
    message_id: int
    rating: int
    comment: str = Field(default="", max_length=500)


@app.post("/api/feedback")
def feedback(body: Rating, user=Depends(current_user)):
    if body.rating not in (-1, 1):
        raise HTTPException(400, "Rating must be +1 or -1")
    with connect() as db:
        owned = db.execute("SELECT m.id FROM messages m JOIN conversations c ON c.id=m.conversation_id WHERE m.id=? AND c.user_id=? AND m.role='assistant'",
                           (body.message_id, user["id"])).fetchone()
        if not owned:
            raise HTTPException(404, "Message not found")
        db.execute("""INSERT INTO feedback(message_id,user_id,rating,comment) VALUES (?,?,?,?)
          ON CONFLICT(message_id) DO UPDATE SET rating=excluded.rating,comment=excluded.comment""",
          (body.message_id, user["id"], body.rating, body.comment))
    return {"ok": True}


@app.get("/api/feedback")
def all_feedback(user=Depends(current_user)):
    require_admin(user)
    with connect() as db:
        return [dict(r) for r in db.execute("""SELECT f.rating,f.comment,f.created_at,u.username,m.content AS answer
          FROM feedback f JOIN users u ON u.id=f.user_id JOIN messages m ON m.id=f.message_id ORDER BY f.id DESC""")]
