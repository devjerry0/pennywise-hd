"""Make HD GraphQL calls from inside a real Patchright browser context.

Trades latency (~3-5s per call) for durability: the browser carries the full
Akamai sensor.js trust profile, so we don't burn IP trust like curl_cffi does.
Use for low-frequency polls (every 8h per store, per spec)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from patchright.async_api import async_playwright

GRAPHQL_URL = "https://apionline.homedepot.com/federation-gateway/graphql"


async def _post(op: str, query: str, variables: dict[str, Any]) -> dict[str, Any]:
    body = {"operationName": op, "variables": variables, "query": query}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1440, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            locale="en-US",
            timezone_id="America/New_York",
        )
        page = await context.new_page()
        # Warm up: visit clearance landing so referer + akamai cookies are real
        await page.goto(
            "https://www.homedepot.com/b/Special-Values/N-5yc1vZc1pi",
            wait_until="domcontentloaded",
            timeout=60_000,
        )
        await page.wait_for_timeout(5_000)

        # Fire the GraphQL POST via the page's fetch — runs in the real JS context
        # with all cookies and sensor.js trust already established.
        result = await page.evaluate(
            """async ({ url, op, body }) => {
              const r = await fetch(url + "?opname=" + op, {
                method: "POST",
                credentials: "include",
                headers: {
                  "content-type": "application/json",
                  "accept": "application/json",
                  "x-experience-name": "general-merchandise",
                },
                body: JSON.stringify(body),
              });
              const text = await r.text();
              return { status: r.status, body: text };
            }""",
            {"url": GRAPHQL_URL, "op": op, "body": body},
        )
        await browser.close()
    if result["status"] >= 400 and result["status"] != 206:
        raise RuntimeError(f"HD returned {result['status']}: {result['body'][:200]}")
    return json.loads(result["body"])


def search_clearance(store_id: str, zip_code: str, nav_param: str = "5yc1vZc1pi") -> dict[str, Any]:
    from .queries import SEARCH_MODEL_QUERY

    return asyncio.run(
        _post(
            "searchModel",
            SEARCH_MODEL_QUERY,
            {
                "navParam": nav_param,
                "storeId": store_id,
                "zipCode": zip_code,
                "startIndex": 0,
                "pageSize": 24,
                "orderBy": {"field": "PRICE", "order": "ASC"},
                "storefilter": "ALL",
                "channel": "DESKTOP",
                "skipInstallServices": True,
                "skipFavoriteCount": True,
                "skipKPF": True,
                "skipSpecificationGroup": True,
                "skipSubscribeAndSave": True,
                "skipDiscoveryZones": True,
            },
        )
    )


def product_detail(item_id: str, store_id: str, zip_code: str) -> dict[str, Any]:
    from .queries import PRODUCT_QUERY

    return asyncio.run(
        _post(
            "productClientOnlyProduct",
            PRODUCT_QUERY,
            {
                "skipSpecificationGroup": False,
                "skipSubscribeAndSave": False,
                "skipKPF": False,
                "itemId": item_id,
                "storeId": store_id,
                "zipCode": zip_code,
            },
        )
    )
