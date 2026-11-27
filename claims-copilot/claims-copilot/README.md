# Cashless Claims Copilot

Rules decide, AI explains, humans approve.

## Run
Backend (terminal 1):
    cd backend
    pip install -r requirements.txt
    python gen_claims.py        # only if you edit the claims
    python selftest.py          # all 12 scenarios should print OK
    uvicorn main:app --reload --port 8000

Frontend (terminal 2):
    cd frontend
    npm install
    npm run dev                 # open http://localhost:5173

Optional live LLM extraction: set ANTHROPIC_API_KEY (and CLAIMS_MODEL if you want another model), tick the checkbox in Hospital intake.
Without a key the app uses cached extraction, so the demo never depends on Wi-Fi.
