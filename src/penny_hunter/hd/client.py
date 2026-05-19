import json
import uuid
from pathlib import Path
from typing import Any

from curl_cffi import requests as curl_requests

from .queries import PRODUCT_QUERY, SEARCH_MODEL_QUERY

GRAPHQL_URL = "https://apionline.homedepot.com/federation-gateway/graphql"

_HEADERS_PATH = Path(__file__).resolve().parents[3] / "captures" / "mobile" / "headers.json"
_COOKIES_PATH = Path(__file__).resolve().parents[3] / "captures" / "web" / "akamai_cookies.json"

# Per-operation x-experience-name. Validated against live HD on 2026-05-19:
#   browse-desktop      → searchModel and other listing/browse calls
#   general-merchandise → productClientOnlyProduct and other PDP calls
# Using the wrong one yields a canned 206 + {"data":{"Generic Errors API":null}} response.
_XN_FOR_OP = {
    "searchModel": "browse-desktop",
    "productClientOnlyProduct": "general-merchandise",
}

_WEB_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Origin": "https://www.homedepot.com",
    "Referer": "https://www.homedepot.com/",
    "x-hd-dc": "origin",
    "x-debug": "false",
    "x-thd-customer-token": "",
}

_GENERIC_ERROR_PHRASE = "Generic Errors API"
_BLOCK_PHRASES = ("Pardon Our Interruption", "Access Denied", "<html")


def _load_headers() -> dict[str, str]:
    if not _HEADERS_PATH.exists():
        return dict(_WEB_HEADERS)
    payload = json.loads(_HEADERS_PATH.read_text())
    headers = dict(_WEB_HEADERS)
    headers.update(payload.get("extra") or {})
    if ua := payload.get("user_agent"):
        headers["User-Agent"] = ua
    return headers


def _load_cookies() -> tuple[dict[str, str], str | None]:
    if not _COOKIES_PATH.exists():
        return {}, None
    payload = json.loads(_COOKIES_PATH.read_text())
    return payload.get("cookies") or {}, payload.get("user_agent")


class HomeDepotBlockedError(RuntimeError):
    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        snippet: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.snippet = snippet


class HomeDepotClient:
    def __init__(self, impersonate: str = "firefox133", timeout: float = 30.0) -> None:
        self.session = curl_requests.Session(impersonate=impersonate)
        self.timeout = timeout
        self.headers = _load_headers()
        cookies, warm_ua = _load_cookies()
        for name, val in cookies.items():
            self.session.cookies.set(name, val, domain=".homedepot.com")
        if warm_ua:
            self.headers["User-Agent"] = warm_ua
        self.x_user_id = str(uuid.uuid4())

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "HomeDepotClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def search_clearance(
        self,
        store_id: str,
        nav_param: str,
        zip_code: str = "33707",
        start_index: int = 0,
        page_size: int = 24,
    ) -> dict[str, Any]:
        variables = {
            "navParam": nav_param,
            "storeId": store_id,
            "zipCode": zip_code,
            "startIndex": start_index,
            "pageSize": page_size,
            "orderBy": {"field": "PRICE", "order": "ASC"},
            "storefilter": "ALL",
            "channel": "DESKTOP",
            "skipInstallServices": True,
            "skipFavoriteCount": True,
            "skipKPF": True,
            "skipSpecificationGroup": True,
            "skipSubscribeAndSave": True,
            "skipDiscoveryZones": True,
        }
        return self._post(
            "searchModel",
            SEARCH_MODEL_QUERY,
            variables,
            referer=f"https://www.homedepot.com/b/_/N-{nav_param}",
            current_url=f"/b/_/N-{nav_param}",
        )

    def product_detail(self, item_id: str, store_id: str, zip_code: str) -> dict[str, Any]:
        variables = {
            "skipSpecificationGroup": False,
            "skipSubscribeAndSave": False,
            "skipKPF": False,
            "itemId": item_id,
            "storeId": store_id,
            "zipCode": zip_code,
        }
        return self._post(
            "productClientOnlyProduct",
            PRODUCT_QUERY,
            variables,
            referer=f"https://www.homedepot.com/p/{item_id}",
            current_url=f"/p/{item_id}",
        )

    def _post(
        self,
        operation_name: str,
        query: str,
        variables: dict[str, Any],
        referer: str,
        current_url: str,
    ) -> dict[str, Any]:
        body = {"operationName": operation_name, "variables": variables, "query": query}
        headers = dict(self.headers)
        headers["x-experience-name"] = _XN_FOR_OP.get(operation_name, "general-merchandise")
        headers["Referer"] = referer
        headers["X-current-url"] = current_url
        headers["X-Api-Cookies"] = json.dumps({"x-user-id": self.x_user_id})
        resp = self.session.post(
            GRAPHQL_URL,
            params={"opname": operation_name},
            json=body,
            headers=headers,
            timeout=self.timeout,
        )
        text = resp.text or ""
        if resp.status_code in (403, 429):
            raise HomeDepotBlockedError(
                f"HD blocked request: HTTP {resp.status_code}",
                status_code=resp.status_code,
                snippet=text[:200],
            )
        if resp.status_code == 200 and any(p in text for p in _BLOCK_PHRASES):
            raise HomeDepotBlockedError(
                "HD returned 200 with challenge HTML body",
                status_code=200,
                snippet=text[:200],
            )
        if _GENERIC_ERROR_PHRASE in text:
            raise HomeDepotBlockedError(
                f"HD Generic Errors API for {operation_name} "
                f"(wrong x-experience-name or burned IP)",
                status_code=resp.status_code,
                snippet=text[:200],
            )
        resp.raise_for_status()
        return resp.json()
