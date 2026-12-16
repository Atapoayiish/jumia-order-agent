# Phase 1 - Jumia Order Agent - Terminal Test

## Goal
Prove the agent loop works before adding frontend or AWS.

## Files
- `agent.py` - orchestrator + 3 tools + Gemini Brain
- `requirements.txt` - LangGraph + LangChain + Gemini + dotenv
- `.env.example` - template for GOOGLE_API_KEY
- `.env` - your real key, never committed

## Run
```
pip install -r app/agent/requirements.txt
python app/agent/agent.py
```

## Test
```
Where is my order JM-88210?
Change delivery for JM-88210 to tomorrow
What is return policy for phones?
```

See root README.md for full steps, expected results, and troubleshooting.