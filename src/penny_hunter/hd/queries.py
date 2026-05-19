from pathlib import Path

_CAPTURES_DIR = Path(__file__).resolve().parents[3] / "captures"


def _load(name: str) -> str:
    # Prefer mobile captures (more durable per spec section 6) when present.
    mobile = _CAPTURES_DIR / "mobile" / name
    if mobile.exists():
        return mobile.read_text().strip()
    return (_CAPTURES_DIR / "web" / name).read_text().strip()


SEARCH_MODEL_QUERY = _load("searchModel.graphql")
PRODUCT_QUERY = _load("productClientOnlyProduct.graphql")
