"""Fire one real GraphQL request against HD and print the result.

Run after you've ingested a mobile capture (or to test the fallback web queries):

    uv run python -m penny_hunter.tools.trial_poll --store-id 6843 --zip 33701

The first run from a new IP usually requires a warmup browser session via Akamai;
on a residential IP this just works.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..hd.client import HomeDepotBlockedError, HomeDepotClient
from ..hd.parser import parse_search_response

PROJECT_ROOT = Path(__file__).resolve().parents[3]
HEADERS_PATH = PROJECT_ROOT / "captures" / "mobile" / "headers.json"

# Clearance landing page navParam (from /b/Special-Values/N-5yc1vZc1pi).
DEFAULT_NAV_PARAM = "5yc1vZc1pi"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store-id", required=True)
    parser.add_argument("--zip", default="33701")
    parser.add_argument("--nav-param", default=DEFAULT_NAV_PARAM)
    parser.add_argument("--save", type=Path, default=None, help="save raw response to file")
    args = parser.parse_args()

    if HEADERS_PATH.exists():
        print(f"using mobile headers from {HEADERS_PATH}")
    else:
        print("no mobile headers yet — using web fallback (may trip Akamai sooner)")

    with HomeDepotClient() as client:
        try:
            payload = client.search_clearance(args.store_id, args.nav_param)
        except HomeDepotBlockedError as e:
            print(f"BLOCKED: {e}", file=sys.stderr)
            print(f"  status={e.status_code}", file=sys.stderr)
            print(f"  snippet={e.snippet!r}", file=sys.stderr)
            return 2

    if args.save:
        args.save.write_text(json.dumps(payload, indent=2))
        print(f"saved raw response to {args.save}")

    pairs = parse_search_response(payload)
    print(f"parsed {len(pairs)} product observations")
    for sku, obs in pairs[:10]:
        print(f"  {sku.sku:>10s}  ${obs.price:>7.2f}  ending={obs.price_ending}  {sku.title or ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
