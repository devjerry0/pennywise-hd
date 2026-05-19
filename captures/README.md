# Captures

GraphQL query strings and (eventually) mobile request headers that the crawler replays.

## Directory layout

```
captures/
├── web/                              # web-flavored queries mined from public scraper repos
│   ├── searchModel.graphql           # listing/clearance query (840 lines, projected1 gist)
│   └── productClientOnlyProduct.graphql  # PDP query (261 lines, joeygallegos repo)
├── mobile/                           # mobile-flavored captures from YOUR HTTP Toolkit session
│   ├── searchModel.graphql           # (drop here when captured)
│   ├── productClientOnlyProduct.graphql
│   └── headers.json                  # mobile headers + user-agent + x-experience-name
└── research/                         # raw scraper-repo clones (gitignored)
```

`hd/queries.py` prefers `mobile/` if present, otherwise falls back to `web/`.

---

## HTTP Toolkit capture playbook

The web queries above will work but Akamai eventually blocks the IP after enough requests. Mobile-flavored requests (different TLS fingerprint, different `x-experience-name`, app User-Agent) get gentler treatment from Akamai. One-time setup, durable thereafter.

### 1. Install HTTP Toolkit
- Download: https://httptoolkit.com (free tier is enough)
- Open it on your Mac

### 2. Spawn an intercepted Android emulator
- Click "Intercept" tab
- Pick **"Android device via ADB"** → "Android emulator" → click to launch
- HTTP Toolkit downloads + boots an emulator with its CA already trusted and Frida pre-loaded for cert pinning bypass

### 3. Install the HD app inside the emulator
- In the emulated Android, open Play Store
- Sign in with any Google account
- Search "Home Depot" → install → open

### 4. Trigger the requests we want
With the HD app open, do these in order:
- Tap the **Special Values / clearance** tile (captures `searchModel` against clearance navParam)
- Tap any product → wait for full load (captures `productClientOnlyProduct`)
- Search for something common, e.g. "drill" (captures `searchModel` with keyword variant)
- Open store info → set your local store (captures the store-selection mutation, useful later)

### 5. Pull the captures out of HTTP Toolkit
- In HTTP Toolkit's "View" tab, filter URL contains `graphql`
- For each interesting request:
  - Right-click → **Copy as cURL**
  - Paste into a file under `captures/mobile/` named after the operation, e.g. `searchModel_curl.txt`
- Or: select all GraphQL requests → File → **Export as HAR** → save to `captures/mobile/session.har`

### 6. Convert captures to project files
From repo root:
```bash
uv run python -m penny_hunter.tools.capture_ingest captures/mobile/session.har
```
This pulls the query strings, variables, and headers out of the capture and writes:
- `captures/mobile/searchModel.graphql`
- `captures/mobile/productClientOnlyProduct.graphql`
- `captures/mobile/headers.json`

`hd/queries.py` and `hd/client.py` pick them up automatically on next import.

### 7. Verify
```bash
uv run python -m penny_hunter.tools.trial_poll --store-id <your-local-store>
```
Prints the first page of clearance products from your store. Shows what we'd be polling on the 8-hour cadence.

---

## What goes in `headers.json`

```json
{
  "user_agent": "TheHomeDepot/Android/2026.x.x ...",
  "x_experience_name": "general-merchandise",
  "extra": {
    "x-thd-customer-token": "",
    "x-thd-app-version": "..."
  }
}
```

Capture the **exact** header set including order — Akamai cares about presence, order, and capitalization (spec section 5).
