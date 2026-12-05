# Roadwise — Project Document Assistant

Assignment 3 of the Rodic Full Stack Developer Case Study. A document-grounded, page-cited assistant for road-project engineers, with package-level access control, amendment precedence, OCR, background indexing, and a reproducible evaluation.

> **Data note:** The only supplied file was the assignment PDF. The app generates a **fictional 25-PDF demo corpus**: six circulars, eight sets of minutes, two image-only scans, a table and supporting project documents. This is **not** Rodic's Day-0 corpus or a simulation of its ~600 pages. Upload the actual PDFs if supplied later and replace/extend `evaluation/questions.json` with their expected pages.

## Start

```sh
docker compose up --build
```

Open **http://localhost:8000**. Docker installs Tesseract OCR and persists SQLite and uploaded PDFs in the `assistant_data` volume. First boot generates and indexes the fictional corpus; subsequent boots keep existing data and add any missing seed documents. Sample accounts (all password **`Demo123!`**): `admin`, `engineer1` (PKG-1), `engineer2` (PKG-2), `engineer3` (PKG-3), `head` (all packages). Change these passwords before public deployment. This is a local case-study demo, not a production identity service.

Local development: Python **3.11/3.12**, Tesseract OCR on `PATH`, `pip install -r requirements.txt`, then `uvicorn app.main:app --reload`. Set `DATA_DIR` for an isolated data folder. `DEMO_SEED=0` disables demo data. API docs: `/docs`.

## Model / key

The optional provider is **Google Gemini**, via Google's [OpenAI-compatible chat-completions endpoint](https://ai.google.dev/gemini-api/docs/openai). Put `GEMINI_API_KEY=...` in a local `.env` next to `compose.yaml` (copy `.env.example`), then restart Compose. **Do not commit `.env` or paste the key into source.** The panel can supply its own key. The ordered, configurable four-model cascade is:

1. `gemini-3.8-flash`
2. `gemini-3.6-flash`
3. `gemini-3.5-flash-lite`
4. `gemini-4-hydrogen`

These model IDs appear in [Google's model list](https://ai.google.dev/gemini-api/docs/models); availability and quotas depend on the key. Override the order with comma-separated `GEMINI_MODELS`, or the endpoint with `GEMINI_BASE_URL`. Rate limits, timeouts, unavailable models and invalid responses try the next model. A rejected key stops model attempts; exhaustion or no key uses the extractive fallback. The answer shows which model (or fallback) selected evidence. **Live provider check passed:** amendment, historical as-on answer, restricted question, table and scanned-page question; `gemini-3.6-flash` and `gemini-3.5-flash-lite` were selected on different queries, confirming real-key failover. The key remains local and Git-ignored.

Each model is restricted to selecting **retrieved evidence IDs**. It does not author uncited factual prose. The server validates IDs against SQL-filtered passages and applies the same content-support check regardless of which model selected them. The SSE endpoint sends an immediate status, then constructs and streams each cited statement in sequence, persisting the completed answer at the end. This deliberately favors defensible citations over conversational eloquence. The key is never sent to the browser.

## Architecture / data model

```
browser (vanilla JS/CSS) → FastAPI (cookie session, per-route authorization)
                             ├─ SQLite WAL: users, sessions, documents, chunks,
                             │              FTS5, conversations, messages, feedback
                             ├─ background PDF indexing thread → PyMuPDF → Tesseract
                             ├─ SQL-scoped FTS5 retrieval → as-on rule → Gemini cascade → cited answer
                             └─ protected PDF/page renderer + passage highlight overlay
```

- `documents`: logical ID, version, title/type, issue/effective dates, package, amended logical ID/clause, active flag, status (`queued`, `processing`, `ready`, `failed`), error and PDF path. Corrections use the **same logical ID**. In one transaction the old version is deactivated and its FTS/chunk rows removed **before** the new version is queued; no old PDF or passage can be served. A failed replacement is visible as failed and requires re-upload.
- `chunks`: page-local text, clause/section marker, table flag and parent document ID. Numbered clauses are separated. Detected table cells stay together as one passage (fallback: regular page text if detection fails). Textless pages get OCR. Uploaded PDF files remain outside the database. Indexing status is durable and queued/processing jobs resume at startup. A table row is surfaced with its header when used in an answer.
- `chunks_fts`: SQLite FTS5 keyword index, with an exact-clause lookup that promotes numbered clauses. Retrieval joins `documents` with **package and effective-date predicates in SQL**. An engineer may search global and assigned-package documents; head office/admin can search all. No hidden source is retrieved and later merely masked. All PDF, page image, passage, document list and feedback endpoints independently check authorization. Access to replaced versions returns 404.
- Circulars name a `logical_id` and clause. The latest effective circular up to the optional **as-on date** is promoted for the matching clause, with original and circular cited together. A circular's effective date, rather than issue date, controls applicability. Questions outside the evidence receive an explicit no-answer response and closest permitted passages. Follow-ups carry the previous question's layer context (e.g. “and for DBM?” after WMM).
- `users` / `sessions`: PBKDF2 password hashes, random 12-hour HttpOnly SameSite session cookies. Admins can edit each seeded engineer's package assignments in Upload & Index. `conversations` / `messages`: user-owned conversation history. `feedback`: per-answer vote and comment, admin-only listing. Uploads require admin; filenames are random, PDF signature/structure checked, size capped at 25 MB. Browser citations are clickable buttons built with safe DOM text nodes; the viewer highlights matched words from the retrieved passage. Set `COOKIE_SECURE=1` behind HTTPS.

**Stack rationale:** FastAPI is compact and testable; PyMuPDF retains PDF page positions and tables; Tesseract reads scanned pages; SQLite FTS5 offers reproducible exact-clause search and durable local operation without another service. A single container makes the one-command demo straightforward. The extraction/answer layer can later be replaced with hybrid embeddings and a production job queue for larger corpora.

## Demo walkthrough (3–5 minutes)

1. Sign in as `engineer1`; ask **“What does clause 4.12.3 say about density testing frequency?”**. Show original specification and newer circular citations; click a citation to see page highlights.
2. **Variant C:** Set **As on** to `2025-02-01`; ask again. The March circular should disappear. Try WMM clause 6.1.2 on `2025-05-31` versus `2025-06-01` (150 mm versus 120 mm).
3. Ask for **WMM field-density frequency** and **night traffic diversion at 3+200** (OCR). Ask “and for DBM?” after a WMM question. Ask an unrelated lunar-project question to see no-answer.
4. Ask about the **PKG-2 west culvert** as `engineer1`; inspect closest passages and directly request the minutes PDF/API (404). Sign in as `engineer2` and repeat (the minutes are available).
5. As `admin`, upload a corrected PDF with the **same logical ID** (`contract`), observe queued → processing → ready. Ask clause 13.3 again; only new text can be retrieved. Show feedback and run the tests/evaluation.

The requested screen recording must be captured from a live run on your machine; see `DEMO_SCRIPT.md` for a timed narration. A source-free example video is not fabricated here.

## Evaluation and tests

```sh
docker compose exec assistant python -m pytest -q
docker compose exec assistant python -m evaluation.run
```

The evaluation command deliberately disables Gemini for its reproducible extractive baseline, even if `GEMINI_API_KEY` is configured. To run all 44 questions through the live provider instead, add `--with-model` explicitly; that uses your quota and can produce different numbers.

Optional browser checks on a machine with Chrome: `npm install && npm run test:ui` and `npm run test:visual` (set `CHROME_PATH` and `APP_URL` if needed). They exercise login, chat, clickable citations, page highlighting, document-library search/filter/sort, admin views, and mobile layout. Rebuild the editable slide deck with `npm run build:slides`.

The frontend uses a neutral-first design system in `static/style.css` and dependency-free view logic in `static/app.js`. The document library is a compact table with real client-side name search, category filtering and date/name sorting over the authorized `/api/documents` result. On wide screens, the chat's reference rail lists recently effective, permitted PDFs; after a question, it shows the retrieved passages for that answer. It respects the chosen as-on date and collapses on narrower screens. The same typography, controls, status indicators and focus treatment apply to chat, indexing and feedback. The citation viewer is keyboard-dismissible and keeps focus within the dialog while open.

The **44-question fictional-corpus** set is in `evaluation/questions.json`; each entry specifies user, expected logical document and **1-based PDF page**, optionally an as-on date. The script reports whether the expected page occurs in the top five retrieved passages and whether the answer actually cites it. **Verified in Docker with real Tesseract and no provider key: 44/44 (100%) top-5 page recall and 44/44 (100%) citation accuracy; 15/15 tests pass.** These questions were written against the generated documents, so this is a reproducible smoke benchmark, **not an unbiased estimate on unseen PDFs**.

Fifteen automated tests cover clause/table chunking (including measurements versus clause numbers), SQL access filtering and direct API probes, head-office and engineer package access, Variant C date snapshots, latest-of-two-circulars precedence, OCR ingestion and indexing failure/restart recovery, no-answer and multi-turn follow-up, all 44 expected pages, replacement, disagreement, progressive SSE/feedback/roles, and mocked Gemini cascade failure/success/exhaustion/key rejection.

## Assumptions and scope

- **Chosen variant: C**, because no variant was assigned. The as-on date filters document and circular effective dates in retrieval before the model sees passages. Exact clause lookup (A), table-row display (B), and simple numbered-clause disagreement display (D) are additional behaviors, not claims of complete variant implementations.
- Package IDs are seeded as PKG-1, PKG-2 and PKG-3. Admins can enter other package IDs on upload and assign them to existing engineers; creating additional users is not included in the UI.
- A PDF corrected under the same logical ID replaces all older versions regardless of effective date. Historical as-on queries cannot resurrect replaced erroneous text.
- As-on controls which effective versions/circulars are searchable, not a historical snapshot of users' permissions.
- Clause circulars are matched by metadata; incorrect admin metadata can produce incorrect precedence. Same-rank conflict detection uses a shared numbered clause and distinct active logical documents of the same type; unnumbered semantic contradictions are not inferred.
- The no-key fallback uses a conservative keyword-coverage check to refuse unsupported questions; it is not a proof of semantic answerability. Paraphrases can be missed and related passages can still be mistaken for answers. The Gemini selection path has both mocked failover tests and a real-key check on five representative queries; this is not a guarantee on hidden questions.
- SSE begins with a status event while evidence selection runs, then emits each server-constructed cited statement as it is written. Since Gemini selects evidence IDs rather than writing prose, the stream is intentionally statement-by-statement rather than raw model tokens.
- The generated 25 PDFs are short and fictional, not 600 pages. Retrieval scores on them do not establish accuracy on unseen Rodic documents. For production, use real-world evaluation, dedicated workers, upload scanning, encrypted backups, observability and a managed database.

## Submission checklist

- Source and Docker Compose: this directory. Publish to your Git host and add its link to the submission.
- PPT: `Roadwise_Assignment3.pptx` (11 slides).
- Screen recording: capture the walkthrough above for 3–5 minutes; the harness cannot record a real live run without access to your desktop.
- Day-0 PDFs: if Rodic supplies them later, upload and evaluate them; the demo assumes synthetic data and Variant C.
