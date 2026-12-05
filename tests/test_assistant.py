import io
import json
import os
import time
import urllib.error

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from app.db import connect
from app.indexer import resume_pending, split_text
from app.main import app
from app.retrieval import answer, contextualize, search


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DEMO_SEED", "1")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    # OCR executable is included in Docker; simulate its recognized text on local Windows.
    ocr_texts = iter((
        "SCANNED SITE INSTRUCTION 09. Temporary traffic diversion at chainage 3+200 must have reflective barricades and two flagmen during night work.",
        "SCANNED DRAINAGE INSTRUCTION 14. Shoulder drainage at chainage 7+450 must include a geotextile filter and a 150 mm outlet pipe before the monsoon.",
    ))
    monkeypatch.setattr("pytesseract.image_to_string", lambda image: next(ocr_texts))
    with TestClient(app) as test_client:
        yield test_client


def login(client, username):
    response = client.post("/api/login", json={"username": username, "password": "Demo123!"})
    assert response.status_code == 200
    return response


def user(username):
    with connect() as db:
        return dict(db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone())


def test_chunking_keeps_clause_and_table_together(client):
    assert split_text("Short paragraph\n\nSecond paragraph", 100) == ["Short paragraph\n\nSecond paragraph"]
    with connect() as db:
        chunks = db.execute("SELECT c.* FROM chunks c JOIN documents d ON d.id=c.document_id WHERE d.logical_id='spec' AND c.text LIKE '%4.12.4%'").fetchall()
        assert len(chunks) == 1 and "4.12.3" not in chunks[0]["text"]
        table = db.execute("SELECT c.* FROM chunks c JOIN documents d ON d.id=c.document_id WHERE d.logical_id='manual' AND c.is_table=1").fetchone()
        assert table and "WMM" in table["text"] and "BC" in table["text"]
        passage_id = chunks[0]["id"]
        safety = db.execute("SELECT c.text FROM chunks c JOIN documents d ON d.id=c.document_id WHERE d.logical_id='safety' AND c.text LIKE '%trench%'").fetchone()
        assert safety and "shoring system" in safety["text"]  # 1.5 metres is a measurement, not clause 1.5.
    login(client, "engineer1")
    highlighted = client.get(f"/api/passages/{passage_id}").json()
    assert highlighted["boxes"] and all(0 <= coordinate <= 1 for box in highlighted["boxes"] for coordinate in box)


def test_access_filter_before_retrieval_and_every_document_endpoint(client):
    engineer = user("engineer1")
    restricted = search(engineer, "west culvert chainage 12+400")
    assert all(s["package"] != "PKG-2" for s in restricted)
    assert "could not find" in answer("west culvert chainage 12+400", restricted)[0]
    with connect() as db:
        doc = db.execute("SELECT id FROM documents WHERE logical_id='minutes-p2'").fetchone()[0]
        chunk = db.execute("SELECT id FROM chunks WHERE document_id=?", (doc,)).fetchone()[0]
    login(client, "engineer1")
    assert doc not in [d["id"] for d in client.get("/api/documents").json()]
    for route in (f"/api/documents/{doc}/pdf", f"/api/documents/{doc}/page/1/image", f"/api/passages/{chunk}"):
        assert client.get(route).status_code == 404
    result = client.post("/api/chat", json={"question": "west culvert chainage 12+400"}).json()
    assert "could not find" in result["answer"]
    assert all(s["document_id"] != doc for s in result["sources"])
    login(client, "engineer2")
    assert client.get(f"/api/passages/{chunk}").status_code == 200
    with connect() as db:
        engineer1_id = db.execute("SELECT id FROM users WHERE username='engineer1'").fetchone()[0]
    assert client.patch(f"/api/users/{engineer1_id}/packages", json={"packages":["PKG-2"]}).status_code == 403
    login(client, "admin")
    assert client.patch(f"/api/users/{engineer1_id}/packages", json={"packages":["PKG-1","PKG-2"]}).status_code == 200
    login(client, "engineer1")
    assert client.get(f"/api/passages/{chunk}").status_code == 200
    login(client, "head")
    with connect() as db:
        pkg3 = db.execute("SELECT id FROM documents WHERE logical_id='minutes-p3-a'").fetchone()[0]
    assert client.get(f"/api/documents/{pkg3}/pdf").status_code == 200


def test_amendment_effective_date_and_original_citation(client):
    engineer = user("engineer1")
    question = "What does clause 4.12.3 say about density testing frequency?"
    old = search(engineer, question, "2025-02-01")
    assert all(s["logical_id"] != "circular-07" for s in old)
    current = search(engineer, question, "2025-04-01")
    text, used = answer(question, current)
    assert "one field density test per 250 square metres" in text
    assert {s["logical_id"] for s in used} >= {"spec", "circular-07"}
    assert all(f'[{s["title"]}, page {s["page"]}]' in text for s in used)
    assert "4.12.4" in search(engineer, "What does clause 4.12.4 say?")[0]["text"]
    assert "4.12.3" not in search(engineer, "What does clause 4.12.4 say?")[0]["text"]


def test_variant_c_as_on_snapshots(client):
    engineer = user("engineer1")
    question = "What is WMM lift thickness in clause 6.1.2?"
    before = search(engineer, question, "2025-05-31")
    assert all(source["logical_id"] != "circular-09" for source in before)
    assert "150 mm" in answer(question, before)[0]
    after = search(engineer, question, "2025-06-01")
    amended, used = answer(question, after)
    assert "120 mm" in amended and {source["logical_id"] for source in used} == {"spec", "circular-09"}
    meeting = "north bridge bearing inspection at chainage 5+600"
    assert not any(source["logical_id"] == "minutes-p1-a" for source in search(engineer, meeting, "2025-03-11"))
    assert any(source["logical_id"] == "minutes-p1-a" for source in search(engineer, meeting, "2025-03-12"))


def test_scanned_table_followup_and_no_guess(client):
    engineer = user("engineer1")
    assert any(s["logical_id"] == "scan-01" for s in search(engineer, "night traffic diversion chainage 3+200 barricades"))
    sources = search(engineer, "WMM field density test frequency in the table")
    assert any(s["is_table"] and "WMM" in s["text"] for s in sources)
    assert "WMM | Field density | 1 per 200 sq m" in answer("WMM field density test frequency in the table", sources)[0]
    assert "DBM" in contextualize("and for DBM?", "What is the WMM field density test frequency?")
    no_answer = "What is the astronaut crew size for the lunar project?"
    assert "could not find" in answer(no_answer, search(engineer, no_answer))[0]
    for related_but_unanswered in (
        "What is the cost of the WMM field density test?",
        "What is the penalty for failed density tests?",
        "What is the maximum permitted number of WMM density tests per month?",
    ):
        assert "could not find" in answer(related_but_unanswered, search(engineer, related_but_unanswered))[0]


def test_conversation_followups_keep_context_across_multiple_turns(client):
    login(client, "engineer1")
    first = client.post("/api/chat", json={"question": "What is WMM thickness?"}).json()
    second = client.post("/api/chat", json={"question": "and for DBM?", "conversation_id": first["conversation_id"]}).json()
    third = client.post("/api/chat", json={"question": "and for BC?", "conversation_id": first["conversation_id"]}).json()
    assert second["conversation_id"] == third["conversation_id"] == first["conversation_id"]
    assert "BC" in third["answer"] and "could not find" not in third["answer"]
    assert any("BC wearing course thickness" in source["text"] for source in third["sources"])
    assert "6.1.2" not in contextualize("and for DBM?", "What is WMM thickness under clause 6.1.2?")


def test_44_question_retrieval_and_citations(client, monkeypatch):
    from evaluation.run import evaluate
    with connect() as db:
        assert db.execute("SELECT count(*) FROM documents WHERE active=1 AND status='ready'").fetchone()[0] == 25
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-must-not-be-used")
    def fail_provider(*args, **kwargs):
        raise AssertionError("Baseline evaluation called Gemini")
    monkeypatch.setattr("urllib.request.urlopen", fail_provider)
    assert evaluate() == (44, 44, 44)
    assert os.environ["GEMINI_API_KEY"] == "test-key-that-must-not-be-used"


def make_pdf(text):
    output = io.BytesIO()
    doc = canvas.Canvas(output)
    doc.drawString(40, 700, text)
    doc.save()
    output.seek(0)
    return output


def test_indexing_failure_reason_and_resume_pending_job(client, tmp_path, monkeypatch):
    login(client, "admin")
    blank = io.BytesIO()
    pdf = canvas.Canvas(blank)
    pdf.showPage()
    pdf.save()
    blank.seek(0)
    monkeypatch.setattr("pytesseract.image_to_string", lambda image: "")
    upload = client.post("/api/documents", data={"title": "Unreadable scan", "logical_id": "blank-scan",
      "kind": "other", "package": "all", "issue_date": "2025-01-01", "effective_date": "2025-01-01"},
      files={"file": ("blank.pdf", blank, "application/pdf")})
    assert upload.status_code == 200
    for _ in range(100):
        with connect() as db:
            failed = db.execute("SELECT status,error FROM documents WHERE id=?", (upload.json()["id"],)).fetchone()
        if failed["status"] == "failed":
            break
        time.sleep(.02)
    assert failed["status"] == "failed" and "No readable text" in failed["error"]
    assert client.get("/api/documents").json()[0]["error"]

    path = tmp_path / "uploads" / "resumed.pdf"
    path.write_bytes(make_pdf("17.1 Resumed indexing retains the signed site handover record.").getvalue())
    with connect() as db:
        queued_id = db.execute("""INSERT INTO documents
          (logical_id,version,title,kind,issue_date,effective_date,package,path,status)
          VALUES ('resumed',1,'Resumed document','other','2025-01-01','2025-01-01','all',?,'queued')""",
          (str(path),)).lastrowid
    resume_pending()
    for _ in range(100):
        with connect() as db:
            status = db.execute("SELECT status FROM documents WHERE id=?", (queued_id,)).fetchone()[0]
        if status == "ready":
            break
        time.sleep(.02)
    assert status == "ready"
    assert any(source["logical_id"] == "resumed" for source in search(user("engineer1"), "signed site handover record"))


def test_replacement_removes_old_index_and_old_file_access(client):
    login(client, "admin")
    with connect() as db:
        old = db.execute("SELECT id FROM documents WHERE logical_id='contract' AND active=1").fetchone()[0]
        old_chunk = db.execute("SELECT id FROM chunks WHERE document_id=? LIMIT 1", (old,)).fetchone()[0]
    response = client.post("/api/documents", data={"title": "Corrected Contract", "logical_id": "contract", "kind": "contract",
      "package": "all", "issue_date": "2025-05-01", "effective_date": "2025-05-01"},
      files={"file": ("corrected.pdf", make_pdf("13.3 Revised: written engineer approval AND director signature required."), "application/pdf")})
    assert response.status_code == 200, response.text
    assert response.json()["version"] == 2
    assert client.get(f"/api/documents/{old}/pdf").status_code == 404
    assert client.get(f"/api/passages/{old_chunk}").status_code == 404
    for _ in range(100):
        with connect() as db:
            status = db.execute("SELECT status FROM documents WHERE id=?", (response.json()["id"],)).fetchone()[0]
        if status == "ready":
            break
        time.sleep(.02)
    assert status == "ready"
    sources = search(user("engineer1"), "What does clause 13.3 say?", "2025-06-01")
    assert any("director signature" in s["text"] for s in sources)
    assert all("Variation orders require" not in s["text"] for s in sources)


def test_same_rank_disagreement_shows_both_with_dates(client):
    login(client, "admin")
    response = client.post("/api/documents", data={"title":"Second Contract Conditions", "logical_id":"contract-alt",
      "kind":"contract", "package":"all", "issue_date":"2025-06-01", "effective_date":"2025-06-01"},
      files={"file": ("second.pdf", make_pdf("13.3 Variation orders require director approval only."), "application/pdf")})
    assert response.status_code == 200
    for _ in range(100):
        with connect() as db:
            status = db.execute("SELECT status FROM documents WHERE id=?", (response.json()["id"],)).fetchone()[0]
        if status == "ready":
            break
        time.sleep(.02)
    assert status == "ready"
    question = "What does clause 13.3 say about variation orders?"
    text, used = answer(question, search(user("engineer1"), question, "2025-07-01"))
    assert {s["logical_id"] for s in used} == {"contract", "contract-alt"}
    assert "without choosing" in text and "issued 2025-01-01" in text and "issued 2025-06-01" in text


def test_latest_of_two_circulars_wins(client):
    login(client, "admin")
    response = client.post("/api/documents", data={"title":"Circular 08 Density Amendment", "logical_id":"circular-08",
      "kind":"circular", "package":"all", "issue_date":"2025-06-01", "effective_date":"2025-06-01",
      "amends_logical_id":"spec", "amends_clause":"4.12.3"},
      files={"file": ("circular.pdf", make_pdf("Circular 08 amends clause 4.12.3: one field density test per 100 square metres."), "application/pdf")})
    assert response.status_code == 200
    for _ in range(100):
        with connect() as db:
            status = db.execute("SELECT status FROM documents WHERE id=?", (response.json()["id"],)).fetchone()[0]
        if status == "ready":
            break
        time.sleep(.02)
    assert status == "ready"
    question = "What is the latest field density frequency under clause 4.12.3?"
    text, used = answer(question, search(user("engineer1"), question, "2025-07-01"))
    assert "one field density test per 100 square metres" in text
    assert {s["logical_id"] for s in used} == {"spec", "circular-08"}
    assert "one field density test per 250 square metres" not in text
    direct_question = "What changed to one field density test per 100 square metres?"
    direct_text, direct_used = answer(direct_question, search(user("engineer1"), direct_question, "2025-07-01"))
    assert {s["logical_id"] for s in direct_used} == {"spec", "circular-08"}
    assert "one field density test per 100 square metres" in direct_text


def test_stream_feedback_and_authz(client):
    login(client, "engineer1")
    question = "What does clause 4.12.3 say about density testing frequency?"
    response = client.post("/api/chat/stream", json={"question": question})
    assert response.status_code == 200
    events = [json.loads(line[6:]) for line in response.text.split("\n\n") if line.startswith("data: ")]
    assert [event["type"] for event in events[:2]] == ["status", "sources"]
    assert events[-1]["type"] == "done"
    assert len([event for event in events if event["type"] == "delta"]) >= 3
    streamed = "".join(event["text"] for event in events if event["type"] == "delta").strip()
    assert streamed == client.post("/api/chat", json={"question": question}).json()["answer"]
    with connect() as db:
        persisted = db.execute("SELECT content FROM messages WHERE id=?", (events[-1]["message_id"],)).fetchone()[0]
    assert persisted == streamed
    result = client.post("/api/chat", json={"question": "What is WMM thickness?"}).json()
    assert result["sources"] and result["message_id"]
    assert client.post("/api/feedback", json={"message_id": result["message_id"], "rating": 1, "comment": "Useful"}).status_code == 200
    assert client.get("/api/feedback").status_code == 403
    assert client.post("/api/documents", data={"title":"Forbidden", "logical_id":"forbidden", "kind":"other",
      "package":"all", "issue_date":"2025-01-01", "effective_date":"2025-01-01"},
      files={"file": ("doc.pdf", make_pdf("Secret"), "application/pdf")}).status_code == 403
    login(client, "admin")
    assert client.get("/api/feedback").json()[0]["comment"] == "Useful"


def test_gemini_cascade_selects_only_retrieved_evidence(client, monkeypatch):
    engineer = user("engineer1")
    question = "What does clause 13.3 require for variation orders?"
    sources = search(engineer, question)
    selected_id = sources[0]["id"]
    seen = []

    def fake_urlopen(request, timeout):
        payload = json.loads(request.data)
        seen.append((payload["model"], request.full_url, request.get_header("Authorization"), payload["messages"][1]["content"]))
        if len(seen) == 1:
            raise urllib.error.HTTPError(request.full_url, 429, "rate limit", {}, None)
        if len(seen) == 2:
            return io.BytesIO(json.dumps({"choices": [{"message": {"content": "not JSON"}}]}).encode())
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps({"ids": [selected_id]})}}]}).encode())

    monkeypatch.setenv("GEMINI_API_KEY", "panel-test-key")
    monkeypatch.setenv("GEMINI_MODELS", "gemini-first,gemini-second,gemini-third,gemini-fourth")
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    text, used, model = answer(question, sources, include_model=True)
    assert [item[0] for item in seen] == ["gemini-first", "gemini-second", "gemini-third"]
    assert all(item[1].endswith("/chat/completions") and item[2] == "Bearer panel-test-key" for item in seen)
    assert "Package 2 Site Meeting Minutes" not in seen[0][3]
    assert [s["id"] for s in used] == [selected_id]
    assert model == "gemini-third"
    assert "[Contract Conditions, page 1]" in text


def test_cascade_exhaustion_and_invalid_key_fall_back(client, monkeypatch):
    question = "What does clause 13.3 say?"
    sources = search(user("engineer1"), question)
    monkeypatch.setenv("GEMINI_API_KEY", "bad-key")
    monkeypatch.setenv("GEMINI_MODELS", "one,two,three,four")
    attempts = []

    def throttled(request, timeout):
        attempts.append(json.loads(request.data)["model"])
        raise urllib.error.HTTPError(request.full_url, 429, "rate limit", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", throttled)
    text, used, model = answer(question, sources, include_model=True)
    assert attempts == ["one", "two", "three", "four"]
    assert model.startswith("extractive fallback") and used and "13.3" in text

    attempts.clear()
    def invalid_key(request, timeout):
        attempts.append(json.loads(request.data)["model"])
        raise urllib.error.HTTPError(request.full_url, 401, "invalid key", {}, None)
    monkeypatch.setattr("urllib.request.urlopen", invalid_key)
    assert answer(question, sources, include_model=True)[2].startswith("extractive fallback")
    assert attempts == ["one"]


def test_model_cannot_turn_related_but_unanswered_passage_into_answer(client, monkeypatch):
    question = "What is the cost of the WMM field density test?"
    sources = search(user("engineer1"), question)
    assert sources
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODELS", "gemini-test")
    selected_id = sources[0]["id"]
    monkeypatch.setattr("urllib.request.urlopen", lambda request, timeout: io.BytesIO(json.dumps({
        "choices": [{"message": {"content": json.dumps({"ids": [selected_id]})}}],
    }).encode()))
    text, used, model = answer(question, sources, include_model=True)
    assert model == "gemini-test" and not used
    assert "could not find" in text
