"""Run against the seeded corpus: python -m evaluation.run [--with-model]."""
import argparse
import json
import os
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from app.db import connect, init
from app.retrieval import answer, search


import utils.transport
import utils.session
def evaluate(use_model=False):
    init()
    questions = json.loads((Path(__file__).parent / "questions.json").read_text())
    retrieved = cited = 0
    # The reported baseline must be reproducible regardless of whether Compose
    # currently has a Gemini key. A provider run is explicitly opt-in.
    scope = nullcontext() if use_model else patch.dict(os.environ, {"GEMINI_API_KEY": ""})
    with scope:
        for case in questions:
            with connect() as db:
                user = dict(db.execute("SELECT * FROM users WHERE username=?", (case["user"],)).fetchone())
            sources = search(user, case["question"], case.get("as_on"), 5)
            hit = any(s["logical_id"] == case["expected"] and s["page"] == case["page"] for s in sources[:5])
            text, used = answer(case["question"], sources)
            cite = any(s["logical_id"] == case["expected"] and s["page"] == case["page"] for s in used)
            retrieved += hit
            cited += cite
            print(f'{"PASS" if hit and cite else "MISS"}  top5={hit} cited={cite}  {case["question"]}')
    print(f"Top-5 page recall: {retrieved}/{len(questions)} ({retrieved/len(questions):.1%})")
    print(f"Answer citation accuracy: {cited}/{len(questions)} ({cited/len(questions):.1%})")
    return retrieved, cited, len(questions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate retrieval and citations on the synthetic corpus")
    parser.add_argument("--with-model", action="store_true", help="Opt in to live Gemini calls for every question")
    evaluate(use_model=parser.parse_args().with_model)
