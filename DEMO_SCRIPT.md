# Roadwise demo script · 4 minutes

**0:00–0:25 — Start and identity.** Run `docker compose up --build`, open localhost:8000. Sign in as `engineer1`. Explain that the seed corpus is fictional because Rodic's PDFs were not supplied.

**0:25–1:10 — Variant C: current versus historical rule.** Ask for clause 4.12.3. Point to both original (1/500 sq m) and circular (1/250 sq m) and click the citations. Set as-on date to 2025-02-01 and repeat; show only the earlier rule. If time allows, compare WMM clause 6.1.2 before/after 1 June 2025.

**1:10–1:45 — Table, OCR, refusal.** Ask for WMM field-density frequency; open the table row. Ask about night traffic diversion at 3+200; open the scanned page. Ask about lunar crew size; show the explicit refusal and closest passages.

**1:45–2:30 — Permission boundary.** Ask about the PKG-2 culvert as engineer1; get no answer. Directly navigate to its PDF/API URL and show 404. Sign in as engineer2 and show the permitted minutes.

**2:30–3:15 — Replacement and status.** Sign in as admin, upload a one-page corrected PDF using logical ID `contract`, show status and new version. Ask clause 13.3; the old text is absent. Show the feedback screen.

**3:15–4:00 — Evidence.** Run `python -m pytest -q` and `python -m evaluation.run` inside the container. Explain the 44-question top-5/citation metrics on 25 synthetic PDFs, the SQLite package filter, durable indexing state, and why Gemini's four-model cascade only selects retrieved IDs. The UI displays the selected model or extractive fallback.
