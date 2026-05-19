"""Warm an Akamai session by driving a real (stealth-patched) Chromium and dump
the resulting cookies for curl_cffi to reuse. See research/antibot_libs.md."""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass
from pathlib import Path

from patchright.async_api import async_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[3]
COOKIE_JAR_PATH = PROJECT_ROOT / "captures" / "web" / "akamai_cookies.json"

WARMUP_URLS = [
    "https://www.homedepot.com/",
    "https://www.homedepot.com/b/Special-Values/N-5yc1vZc1pi",
]

# Akamai/HD cookies worth keeping; ignore tracking junk.
WANTED_PREFIXES = ("_abck", "bm_", "ak_", "akacd", "AKA", "THD_", "HD_", "_px", "RT")


@dataclass
class WarmedSession:
    user_agent: str
    cookies: dict[str, str]
    saved_at: float

    def to_cookie_header(self) -> str:
        return "; ".join(f"{k}={v}" for k, v in self.cookies.items())


async def _warm() -> WarmedSession:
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
        for url in WARMUP_URLS:
            await page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            # let sensor.js execute and akamai post back
            await page.wait_for_timeout(6_000)
        cookies = await context.cookies()
        ua = await page.evaluate("() => navigator.userAgent")
        await browser.close()

    jar = {
        c["name"]: c["value"]
        for c in cookies
        if any(c["name"].startswith(p) for p in WANTED_PREFIXES)
    }
    return WarmedSession(user_agent=ua, cookies=jar, saved_at=time.time())


def warm_and_save() -> WarmedSession:
    session = asyncio.run(_warm())
    COOKIE_JAR_PATH.parent.mkdir(parents=True, exist_ok=True)
    COOKIE_JAR_PATH.write_text(
        json.dumps(
            {
                "user_agent": session.user_agent,
                "cookies": session.cookies,
                "saved_at": session.saved_at,
            },
            indent=2,
        )
    )
    return session


def load_saved() -> WarmedSession | None:
    if not COOKIE_JAR_PATH.exists():
        return None
    raw = json.loads(COOKIE_JAR_PATH.read_text())
    return WarmedSession(
        user_agent=raw["user_agent"],
        cookies=raw["cookies"],
        saved_at=raw["saved_at"],
    )


if __name__ == "__main__":
    s = warm_and_save()
    print(f"warmed → {COOKIE_JAR_PATH}")
    print(f"  user-agent: {s.user_agent[:80]}...")
    print(f"  cookies: {len(s.cookies)} ({sorted(s.cookies.keys())})")
