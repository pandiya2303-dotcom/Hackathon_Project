import json
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import db
from engine import analyze, tracker_state
from explain import llm_polish, patient_message, reviewer_explanation
from extract import extract

app = FastAPI(title="Cashless Claims Copilot")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
db.init()
CLAIMS = Path(__file__).parent / "data" / "claims"


def packet(cid):
    p = CLAIMS / f"{cid}.json"
    if not p.exists():
        raise HTTPException(404, "Unknown claim")
    return json.loads(p.read_text())


@app.get("/api/claims")
def claims():
    return db.list_claims()


@app.get("/api/claims/{cid}")
def claim(cid: str):
    c = db.get_claim(cid)
    if not c:
        raise HTTPException(404, "Unknown claim")
    pk = packet(cid)
    c["documents"], c["policy_record"] = pk["documents"], pk["policy_record"]
    return c


@app.post("/api/claims/{cid}/analyze")
def run_analysis(cid: str, live: bool = False):
    pk = packet(cid)
    ex, mode = extract(pk, live)
    pk["extracted"] = ex
    f = analyze(pk)
    st = tracker_state(f)
    en = patient_message(f, pk["patient"], "en")
    result = {**f, "extraction_mode": mode, "extracted": ex, "reviewer_explanation": reviewer_explanation(f),
              "patient_message": {"en": llm_polish(en) if live else en, "hi": patient_message(f, pk["patient"], "hi")}}
    for step in ("Document Check", "Coverage Review"):
        db.audit(cid, "AI Copilot", f"STAGE: {step}", f"extraction={mode}")
    db.audit(cid, "AI Copilot", "ANALYZED", f"{f['decision_label']} (confidence {f['confidence']:.0%})", f["decision"])
    db.set_state(cid, st, result)
    return db.get_claim(cid)


class Action(BaseModel):
    action: Literal["approve", "query", "reject"]
    comment: str = ""
    reviewer: str = "Reviewer A"


@app.post("/api/claims/{cid}/action")
def act(cid: str, a: Action):
    c = db.get_claim(cid)
    if not c or not c["analysis"]:
        raise HTTPException(400, "Run the AI analysis first")
    if a.action in ("query", "reject") and not a.comment.strip():
        raise HTTPException(400, "A comment is required to query or reject a claim")
    new = {"approve": {"stage": "Approved", "owner": "Insurer", "pending_action": "Process settlement payout", "delay_reason": "None"},
           "query": {"stage": "Query Raised", "owner": "Hospital", "pending_action": a.comment, "delay_reason": "Reviewer query"},
           "reject": {"stage": "Rejected", "owner": "Insurer", "pending_action": "Closed - notify patient and hospital", "delay_reason": a.comment}}[a.action]
    db.audit(cid, a.reviewer, a.action.upper(), a.comment, c["analysis"]["decision"])
    db.set_state(cid, new)
    return db.get_claim(cid)


class Ask(BaseModel):
    claim_id: str
    question: str = ""
    lang: Literal["en", "hi"] = "en"


@app.post("/api/ask")
def ask(q: Ask):
    c = db.get_claim(q.claim_id)
    if not c:
        raise HTTPException(404, "Unknown claim")
    if q.lang == "hi":
        return {"answer": f"आपका क्लेम अभी {c['owner']} के पास है (चरण: {c['stage']})। लंबित कार्य: {c['pending_action']}। देरी का कारण: {c['delay_reason']}।"}
    return {"answer": f"Your claim is with the {c['owner']} (stage: {c['stage']}). Pending: {c['pending_action']}. Reason for delay: {c['delay_reason']}."}


@app.post("/api/reset")
def reset():
    db.init(reset=True)
    return {"ok": True}
