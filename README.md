# Penny Hunter

Home Depot clearance + pricing anomaly crawler. Spec: `~/Downloads/penny_hunter_research.md`.

## Run

```bash
uv sync
cp .env.example .env   # then edit
uv run penny-hunter    # serves FastAPI on 127.0.0.1:8000
```

Health check:

```bash
curl http://127.0.0.1:8000/healthz
```

## Layout

```
src/penny_hunter/
  __init__.py     entrypoint (uvicorn launcher)
  app.py          FastAPI app
  config.py       pydantic-settings (PH_* env vars)
  db.py           SQLModel engine + init
```

Next: capture HD mobile GraphQL via HTTP Toolkit, then add `hd/client.py`, `models.py`, and the polling job under APScheduler.
