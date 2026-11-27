"""Extraction agent. Live mode calls an LLM on the raw document text; default mode uses the cached extraction
so the demo never depends on Wi-Fi."""
import json
import os
import re

FIELDS = ["patient_name", "age", "policy_no", "hospital", "admission_date", "discharge_date", "diagnosis", "procedure", "doctor",
          "room_type", "room_rate_per_day", "total_amount", "bill_items", "bill_patient_name", "bill_admission_date", "eyes_treated"]
PROMPT = """Extract fields from this hospital claim packet. Return ONLY JSON (no prose, no code fences) shaped as
{{"<field>": {{"value": <value or null>, "confidence": <0..1>}}}} for these fields: {fields}.
bill_items is a list of {{item, qty, unit_price, amount, date}} (date = admission date if not shown).
bill_patient_name and bill_admission_date must be read from the BILL only; patient_name and admission_date from the discharge summary.
Dates as YYYY-MM-DD. Use null and confidence 0 if absent. Lower the confidence for illegible or guessed text.

{docs}"""


def _parse(text):
    return json.loads(re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip())


def _llm(claim):
    import anthropic
    docs = "\n\n".join(f"=== {k} ===\n{v}" for k, v in claim["documents"].items())
    client, last = anthropic.Anthropic(), None
    for _ in range(2):  # retry once on bad JSON
        r = client.messages.create(model=os.getenv("CLAIMS_MODEL", "claude-sonnet-5-5"), max_tokens=3000,
                                   messages=[{"role": "user", "content": PROMPT.format(fields=", ".join(FIELDS), docs=docs)}])
        try:
            data = _parse(r.content[0].text)
            return {k: data.get(k, {"value": None, "confidence": 0}) for k in FIELDS}
        except Exception as e:
            last = e
    raise last


def extract(claim, live=False):
    if live and os.getenv("ANTHROPIC_API_KEY"):
        try:
            return _llm(claim), "live LLM"
        except Exception as e:
            print("live extraction failed, using cache:", e)
    return claim["extracted"], "cached"
