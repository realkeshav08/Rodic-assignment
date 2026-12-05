import json
import os
import re
from datetime import date

from .db import connect
from .llm import select_evidence


STOP = set("what when where which who why how the a an is are was were does do did for in on of to from and or about according give show tell me rule requirement clause please as at this that with under than latest current specify specified".split())
META = set("amended change changed original maximum threshold applies apply can must happen happens happening limit tolerance identifying details long issue issued table have say says number required require permitted deadline needed stretch accompany".split())
LAYERS = ("wmm", "dbm", "gsb", "bc", "subgrade", "embankment")


def terms(text):
    return [w.lower() for w in re.findall(r"[\w]+", text) if len(w) > 1 and w.lower() not in STOP]


def support_tokens(text):
    """Conservative content-word guard for the no-key extractive fallback."""
    def normalize(word):
        word = word.lower()
        if word.endswith("ing") and len(word) > 6:
            return word[:-3]
        if word.endswith("ed") and len(word) > 5:
            return word[:-1]
        if word.endswith("s") and len(word) > 4:
            return word[:-1]
        return word
    return {normalize(word) for word in terms(text) if word not in META}


def contextualize(question, previous):
    if not previous or not re.match(r"^\s*(and |what about |for )", question, re.I):
        return question
    old = previous
    for layer in ("WMM", "DBM", "GSB", "BC", "Subgrade", "Embankment"):
        match = re.search(r"\b" + layer + r"\b", question, re.I)
        if match:
            for prior in ("WMM", "DBM", "GSB", "BC", "Subgrade", "Embankment"):
                if re.search(r"\b" + prior + r"\b", old, re.I):
                    rewritten = re.sub(r"\b" + prior + r"\b", match.group(), old, count=1, flags=re.I)
                    # A layer change does not inherit the previous layer's clause number.
                    rewritten = re.sub(r"\bclause\s+\d+(?:\.\d+){1,4}\b", "", rewritten, flags=re.I)
                    return re.sub(r"\s+", " ", rewritten).strip()
    return old + " " + question


def search(user, question, as_on=None, limit=5):
    """The package predicate is inside SQL retrieval, never a post-generation filter."""
    when = as_on or date.today().isoformat()
    date.fromisoformat(when)
    allowed = json.loads(user["packages"]) if user["role"] == "engineer" else []
    scope = "" if user["role"] != "engineer" else " AND (d.package='all' OR d.package IN (SELECT value FROM json_each(?)))"
    params = [] if user["role"] != "engineer" else [json.dumps(allowed)]
    words = terms(question)
    if not words:
        return []
    match = " OR ".join('"' + word.replace('"', '') + '"' for word in dict.fromkeys(words))
    clause = re.search(r"\b\d+(?:\.\d+){1,4}\b", question)
    with connect() as db:
        rows = db.execute("""SELECT c.id,c.page,c.text,c.section,c.is_table,d.id AS document_id,
          d.logical_id,d.title,d.kind,d.issue_date,d.effective_date,d.package,
          d.amends_logical_id,d.amends_clause,bm25(chunks_fts) AS rank
          FROM chunks_fts JOIN chunks c ON c.id=chunks_fts.rowid
          JOIN documents d ON d.id=c.document_id
          WHERE chunks_fts MATCH ? AND d.active=1 AND d.status='ready' AND d.effective_date<=?""" + scope +
          " ORDER BY rank LIMIT 80", [match, when] + params).fetchall()
        # FTS finds clause numbers as tokens; exact clause gets priority regardless of vector/keyword rank.
        candidates = {r["id"]: dict(r) for r in rows}
        if clause:
            exact = db.execute("""SELECT c.id,c.page,c.text,c.section,c.is_table,d.id AS document_id,
              d.logical_id,d.title,d.kind,d.issue_date,d.effective_date,d.package,
              d.amends_logical_id,d.amends_clause,0 AS rank FROM chunks c
              JOIN documents d ON d.id=c.document_id WHERE d.active=1 AND d.status='ready'
              AND d.effective_date<=? AND (c.text LIKE ? OR d.amends_clause=?)""" + scope + " LIMIT 50",
              [when, "%" + clause.group() + "%", clause.group()] + params).fetchall()
            candidates.update({r["id"]: dict(r) for r in exact})
        # Sort by exact clause, query term coverage, then FTS rank; prefer tables for table questions.
        query_terms = set(words)
        def score(r):
            body = r["text"].lower()
            hits = len([w for w in query_terms if re.search(r"\b" + re.escape(w) + r"\b", body)])
            exact = bool(clause and (clause.group() in body or r["amends_clause"] == clause.group()))
            return (int(exact), hits / max(1, len(query_terms)), int(r["is_table"] and "table" in question.lower()), -r["rank"])
        ranked = sorted(candidates.values(), key=score, reverse=True)
        selected = ranked[:limit]
        # A circular is an authoritative override even if its original clause ranks higher.
        for position, base in enumerate(list(selected)):
            circulars = db.execute("""SELECT c.id,c.page,c.text,c.section,c.is_table,d.id AS document_id,
              d.logical_id,d.title,d.kind,d.issue_date,d.effective_date,d.package,
              d.amends_logical_id,d.amends_clause,0 AS rank FROM documents d
              JOIN chunks c ON c.document_id=d.id WHERE d.active=1 AND d.status='ready'
              AND d.kind='circular' AND d.effective_date<=? AND d.amends_logical_id=?""" + scope +
              " ORDER BY d.effective_date DESC,c.page,c.id", [when, base["logical_id"]] + params).fetchall()
            for circular in circulars:
                overlap = len(set(words) & set(terms(circular["text"])))
                named_layers = [layer for layer in LAYERS if re.search(r"\b" + layer + r"\b", question, re.I)]
                anchored = all(re.search(r"\b" + layer + r"\b", base["text"], re.I) for layer in named_layers)
                if ((clause and circular["amends_clause"] == clause.group() or
                     not clause and position == 0 and overlap >= 2 and anchored) and
                        (not circular["amends_clause"] or circular["amends_clause"] in base["text"])):
                    item = dict(circular)
                    selected = [s for s in selected if s["id"] != item["id"]]
                    selected.insert(0, item)
                    break  # latest effective circular for this clause
        # A question may retrieve the circular directly while the amended base
        # clause ranks below top-k. Bring its authorized original into evidence
        # and replace an older circular with the latest effective amendment.
        if selected and selected[0]["kind"] == "circular" and selected[0]["amends_logical_id"]:
            target = selected[0]
            latest = db.execute("""SELECT c.id,c.page,c.text,c.section,c.is_table,d.id AS document_id,
              d.logical_id,d.title,d.kind,d.issue_date,d.effective_date,d.package,
              d.amends_logical_id,d.amends_clause,0 AS rank FROM documents d
              JOIN chunks c ON c.document_id=d.id WHERE d.active=1 AND d.status='ready'
              AND d.kind='circular' AND d.amends_logical_id=? AND d.amends_clause=?
              AND d.effective_date<=?""" + scope +
              " ORDER BY d.effective_date DESC,c.page,c.id LIMIT 1",
              [target["amends_logical_id"], target["amends_clause"], when] + params).fetchone()
            if latest:
                current = dict(latest)
                selected = [s for s in selected if not (s["kind"] == "circular" and
                            s["amends_logical_id"] == target["amends_logical_id"] and
                            s["amends_clause"] == target["amends_clause"])]
                selected.insert(0, current)
                original = db.execute("""SELECT c.id,c.page,c.text,c.section,c.is_table,d.id AS document_id,
                  d.logical_id,d.title,d.kind,d.issue_date,d.effective_date,d.package,
                  d.amends_logical_id,d.amends_clause,0 AS rank FROM chunks c
                  JOIN documents d ON d.id=c.document_id WHERE d.active=1 AND d.status='ready'
                  AND d.logical_id=? AND d.effective_date<=? AND c.text LIKE ?""" + scope +
                  " ORDER BY c.page,c.id LIMIT 1",
                  [target["amends_logical_id"], when, "%" + target["amends_clause"] + "%"] + params).fetchone()
                if original and all(s["id"] != original["id"] for s in selected):
                    selected.insert(1, dict(original))
        return selected[:max(limit, 6)]


def plan_answer(question, sources):
    """Resolve allowed evidence before rendering any answer text."""
    def refusal(text, model="extractive fallback"):
        return {"selected": [], "model": model, "conflict": [], "circular": None, "refusal": text}
    if not sources:
        return refusal("I could not find an answer in the documents.")
    # Require at least two meaningful terms, or one for short questions; avoid invented answers.
    query = set(terms(question))
    best = set(terms(sources[0]["text"]))
    exact_clause = re.search(r"\b\d+(?:\.\d+){1,4}\b", question)
    if not os.getenv("GEMINI_API_KEY") and not (exact_clause and exact_clause.group() in sources[0]["text"]) and len(query & best) < min(2, len(query)):
        return refusal("I could not find an answer in the documents. Closest passages are below.")
    selected, model = select_evidence(question, sources)
    if not selected:
        return refusal("I could not find an answer in the documents. Closest passages are below.", model)
    # Same-rank, independently authored documents with the same clause are not
    # silently resolved by retrieval score. Show the competing dated sources.
    conflict = []
    if exact_clause:
        matches = [s for s in sources if exact_clause.group() in s["text"] and s["kind"] != "circular"
                   and not s["amends_logical_id"]]
        for first in matches:
            other = next((s for s in matches if s["kind"] == first["kind"] and
                          s["logical_id"] != first["logical_id"] and s["text"].strip() != first["text"].strip()), None)
            if other:
                conflict = [first, other]
                selected = conflict
                break
    # Where the clause has changed, always show original + latest circular, in that order.
    circular = next((s for s in sources if s["kind"] == "circular" and s["amends_logical_id"] and
                     (s["amends_clause"] == exact_clause.group() if exact_clause else s["id"] == sources[0]["id"])), None)
    if circular:
        original = next((s for s in sources if s["logical_id"] == circular["amends_logical_id"]), None)
        if original:
            selected = [original, circular] + [s for s in selected if s["id"] not in (original["id"], circular["id"])]
    selected = selected[:3]
    needed = support_tokens(question)
    evidence = support_tokens(" ".join(s["text"] for s in selected))
    if needed - evidence:
        return refusal("I could not find an answer in the documents. Closest passages are below.", model)
    return {"selected": selected, "model": model, "conflict": conflict, "circular": circular,
            "exact_clause": exact_clause.group() if exact_clause else None, "refusal": None}


def answer_lines(plan, question):
    """Yield one fully cited statement at a time for genuine progressive SSE delivery."""
    if plan["refusal"]:
        yield plan["refusal"]
        return
    selected = plan["selected"]
    conflict = plan["conflict"]
    circular = plan["circular"]
    exact_clause = plan["exact_clause"]
    if conflict:
        refs = "; ".join(f'[{s["title"]}, page {s["page"]}]' for s in conflict)
        yield f"Two same-rank documents give different text for this clause, with no stated amendment; both are shown without choosing between them. {refs}"
    if circular and any(s["id"] == circular["id"] for s in selected):
        yield f'This clause has a later amendment effective {circular["effective_date"]}; the circular governs from that date. [{circular["title"]}, page {circular["page"]}]'
    for source in selected:
        text = source["text"].strip().replace("\n", " ")
        if source["is_table"]:
            rows = source["text"].splitlines()
            row_terms = set(terms(question))
            ranked_rows = sorted(rows[1:], key=lambda r: len(row_terms & set(terms(r))), reverse=True)
            if ranked_rows:
                text = rows[0] + " | " + ranked_rows[0]
        if len(text) > 620 and not (exact_clause and exact_clause.group() in text):
            text = text[:620].rsplit(" ", 1)[0] + "…"
        label = "Amended rule" if source["kind"] == "circular" else "Source passage"
        if conflict:
            label += f' (issued {source["issue_date"]})'
        yield f'{label}: “{text}” [{source["title"]}, page {source["page"]}]'


def answer(question, sources, include_model=False):
    plan = plan_answer(question, sources)
    text = "\n\n".join(answer_lines(plan, question))
    result = (text, plan["selected"])
    return (*result, plan["model"]) if include_model else result
