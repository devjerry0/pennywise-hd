"""Parse an HTTP Toolkit capture into project-ready query + header files.

Supports:
  - HAR exports (.har) — File → Export as HAR in HTTP Toolkit
  - cURL strings   (.txt / .sh) — Right-click → Copy as cURL, pasted into a file
"""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MOBILE_DIR = PROJECT_ROOT / "captures" / "mobile"

GRAPHQL_HOST = "apionline.homedepot.com"
KNOWN_OPS = {"searchModel", "productClientOnlyProduct"}


def _is_graphql_url(url: str) -> bool:
    return GRAPHQL_HOST in url and "/graphql" in url


def _parse_har(path: Path) -> list[dict[str, Any]]:
    har = json.loads(path.read_text())
    out: list[dict[str, Any]] = []
    for entry in har.get("log", {}).get("entries", []):
        req = entry.get("request", {})
        url = req.get("url", "")
        if not _is_graphql_url(url):
            continue
        body_text = (req.get("postData") or {}).get("text") or ""
        if not body_text:
            continue
        try:
            body = json.loads(body_text)
        except json.JSONDecodeError:
            continue
        headers = {h["name"]: h["value"] for h in req.get("headers", [])}
        out.append({"url": url, "body": body, "headers": headers})
    return out


def _parse_curl(path: Path) -> list[dict[str, Any]]:
    text = path.read_text()
    tokens = shlex.split(text.replace("\\\n", " "))
    url = ""
    body_text = ""
    headers: dict[str, str] = {}
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "curl":
            pass
        elif tok in ("-H", "--header") and i + 1 < len(tokens):
            name, _, val = tokens[i + 1].partition(":")
            headers[name.strip()] = val.strip()
            i += 1
        elif tok in ("--data", "--data-raw", "--data-binary", "-d") and i + 1 < len(tokens):
            body_text = tokens[i + 1]
            i += 1
        elif tok.startswith("http"):
            url = tok
        i += 1
    if not (_is_graphql_url(url) and body_text):
        return []
    try:
        body = json.loads(body_text)
    except json.JSONDecodeError:
        return []
    return [{"url": url, "body": body, "headers": headers}]


def _strip_volatile_headers(headers: dict[str, str]) -> dict[str, str]:
    drop = {
        "cookie", "authorization", "x-amzn-trace-id", "x-request-id",
        "content-length", "host", "accept-encoding", "connection",
    }
    return {k: v for k, v in headers.items() if k.lower() not in drop}


def _write_query(op_name: str, query: str) -> Path:
    MOBILE_DIR.mkdir(parents=True, exist_ok=True)
    path = MOBILE_DIR / f"{op_name}.graphql"
    path.write_text(query.strip() + "\n")
    return path


def _write_headers(headers: dict[str, str], user_agent: str | None) -> Path:
    MOBILE_DIR.mkdir(parents=True, exist_ok=True)
    cleaned = _strip_volatile_headers(headers)
    payload = {
        "user_agent": user_agent or cleaned.get("User-Agent") or cleaned.get("user-agent", ""),
        "x_experience_name": (
            cleaned.get("x-experience-name") or cleaned.get("X-Experience-Name", "")
        ),
        "extra": cleaned,
    }
    path = MOBILE_DIR / "headers.json"
    path.write_text(json.dumps(payload, indent=2) + "\n")
    return path


def ingest(path: Path) -> dict[str, list[str]]:
    entries = _parse_har(path) if path.suffix.lower() == ".har" else _parse_curl(path)

    seen_ops: dict[str, str] = {}
    last_headers: dict[str, str] = {}
    last_user_agent: str | None = None

    for e in entries:
        body = e["body"]
        op = body.get("operationName")
        q = body.get("query") or ""
        if not op or not q or op not in KNOWN_OPS:
            continue
        if op not in seen_ops:
            seen_ops[op] = q
        last_headers = e["headers"]
        last_user_agent = last_headers.get("User-Agent") or last_headers.get("user-agent")

    written = {"queries": [], "headers": []}
    for op, q in seen_ops.items():
        written["queries"].append(str(_write_query(op, q)))
    if last_headers:
        written["headers"].append(str(_write_headers(last_headers, last_user_agent)))
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="path to .har or .txt/.sh curl dump")
    args = parser.parse_args()

    if not args.capture.exists():
        print(f"not found: {args.capture}", file=sys.stderr)
        return 2

    result = ingest(args.capture)
    if not result["queries"]:
        print("no usable GraphQL operations found in capture", file=sys.stderr)
        print(f"(looked for: {sorted(KNOWN_OPS)})", file=sys.stderr)
        return 1

    print("wrote:")
    for p in result["queries"] + result["headers"]:
        print(f"  {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
