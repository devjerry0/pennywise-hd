import json
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, func, select

from ..db import engine
from ..models import Alert, Observation, Sku

router = APIRouter()

PENNY_ENDINGS = {".02", ".03", ".06"}


def get_db_session() -> Generator[Session]:
    session = Session(engine)
    try:
        yield session
    finally:
        session.close()


def _serialize_alert(alert: Alert) -> dict[str, Any]:
    try:
        details = json.loads(alert.details_json) if alert.details_json else None
    except json.JSONDecodeError:
        details = alert.details_json
    return {
        "id": alert.id,
        "sku": alert.sku,
        "store_id": alert.store_id,
        "alert_type": alert.alert_type,
        "score": alert.score,
        "details_json": details,
        "sent_at": alert.sent_at,
        "claimed_at": alert.claimed_at,
    }


@router.get("/alerts")
def list_alerts(
    limit: int = Query(50, ge=1, le=500),
    claimed: bool | None = None,
    session: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    stmt = select(Alert)
    if claimed is True:
        stmt = stmt.where(Alert.claimed_at.is_not(None))
    elif claimed is False:
        stmt = stmt.where(Alert.claimed_at.is_(None))
    stmt = stmt.order_by(Alert.sent_at.desc()).limit(limit)
    alerts = session.exec(stmt).all()
    return [_serialize_alert(a) for a in alerts]


@router.post("/alerts/{alert_id}/claim")
def claim_alert(
    alert_id: int,
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    alert = session.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.claimed_at = datetime.now(UTC)
    session.add(alert)
    session.commit()
    session.refresh(alert)
    return _serialize_alert(alert)


@router.get("/watch")
def watch_list(session: Session = Depends(get_db_session)) -> list[dict[str, Any]]:
    cutoff = datetime.now(UTC) - timedelta(days=30)
    candidate_stmt = select(Observation).where(
        Observation.observed_at >= cutoff,
        Observation.price_ending.in_(PENNY_ENDINGS),
    )
    candidates = session.exec(candidate_stmt).all()
    if not candidates:
        return []

    watch_skus = {obs.sku for obs in candidates}
    first_seen: dict[str, datetime] = {}
    for obs in candidates:
        existing = first_seen.get(obs.sku)
        if existing is None or obs.observed_at < existing:
            first_seen[obs.sku] = obs.observed_at

    obs_stmt = (
        select(Observation)
        .where(Observation.sku.in_(watch_skus))
        .order_by(Observation.observed_at.desc())
    )
    all_obs = session.exec(obs_stmt).all()

    latest_per_store: dict[str, dict[str, Observation]] = {}
    for obs in all_obs:
        per_store = latest_per_store.setdefault(obs.sku, {})
        if obs.store_id not in per_store:
            per_store[obs.store_id] = obs

    sku_stmt = select(Sku).where(Sku.sku.in_(watch_skus))
    skus = {s.sku: s for s in session.exec(sku_stmt).all()}

    now = datetime.now(UTC)
    result: list[dict[str, Any]] = []
    for sku_id in watch_skus:
        sku_row = skus.get(sku_id)
        first = first_seen[sku_id]
        if first.tzinfo is None:
            first = first.replace(tzinfo=UTC)
        days_since = (now - first).days
        stores = []
        for store_id, obs in latest_per_store.get(sku_id, {}).items():
            stores.append(
                {
                    "store_id": store_id,
                    "price": obs.price,
                    "price_ending": obs.price_ending,
                    "inventory_status": obs.inventory_status,
                    "bay": obs.bay,
                    "aisle": obs.aisle,
                    "observed_at": obs.observed_at,
                }
            )
        result.append(
            {
                "sku": sku_id,
                "title": sku_row.title if sku_row else None,
                "brand": sku_row.brand if sku_row else None,
                "category": sku_row.category if sku_row else None,
                "days_since_first_seen_clearance": days_since,
                "stores": stores,
            }
        )
    return result


@router.get("/skus/{sku}/observations")
def sku_observations(
    sku: str,
    limit: int = Query(100, ge=1, le=1000),
    session: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    stmt = (
        select(Observation)
        .where(Observation.sku == sku)
        .order_by(Observation.observed_at.desc())
        .limit(limit)
    )
    observations = session.exec(stmt).all()
    return [
        {
            "id": obs.id,
            "sku": obs.sku,
            "store_id": obs.store_id,
            "price": obs.price,
            "price_ending": obs.price_ending,
            "inventory_status": obs.inventory_status,
            "bay": obs.bay,
            "aisle": obs.aisle,
            "observed_at": obs.observed_at,
            "observed_date": obs.observed_date,
        }
        for obs in observations
    ]


@router.get("/stats")
def stats(session: Session = Depends(get_db_session)) -> dict[str, int]:
    total_skus = session.exec(select(func.count()).select_from(Sku)).one()
    total_observations = session.exec(select(func.count()).select_from(Observation)).one()
    week_ago = datetime.now(UTC) - timedelta(days=7)
    alerts_last_7d = session.exec(
        select(func.count()).select_from(Alert).where(Alert.sent_at >= week_ago)
    ).one()
    month_ago = datetime.now(UTC) - timedelta(days=30)
    penny_candidates = session.exec(
        select(func.count(func.distinct(Observation.sku))).where(
            Observation.observed_at >= month_ago,
            Observation.price_ending.in_(PENNY_ENDINGS),
        )
    ).one()
    return {
        "total_skus": int(total_skus or 0),
        "total_observations": int(total_observations or 0),
        "alerts_last_7d": int(alerts_last_7d or 0),
        "penny_candidates_active": int(penny_candidates or 0),
    }
