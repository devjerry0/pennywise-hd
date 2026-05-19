from datetime import UTC, datetime, timedelta

from sqlmodel import Session, select

from ..models import NationalPenny, Observation, Sku

PENNY_ALERT_THRESHOLD = 6

_LATE_ENDINGS = {".02", ".03"}
_CLEARANCE_ENDINGS = {".02", ".03", ".06"}


def _earliest_clearance_at(session: Session, sku: str) -> datetime | None:
    stmt = (
        select(Observation.observed_at)
        .where(Observation.sku == sku)
        .where(Observation.price_ending.in_(_CLEARANCE_ENDINGS))
        .order_by(Observation.observed_at.asc())
        .limit(1)
    )
    return session.exec(stmt).first()


def _has_recent_national(session: Session, sku: str, within_days: int = 14) -> bool:
    cutoff = datetime.now(UTC) - timedelta(days=within_days)
    stmt = (
        select(NationalPenny.id)
        .where(NationalPenny.sku == sku)
        .where(NationalPenny.reported_at >= cutoff)
        .limit(1)
    )
    return session.exec(stmt).first() is not None


def penny_score(session: Session, sku: Sku, observation: Observation) -> tuple[float, dict]:
    if sku is None or observation is None:
        return 0.0, {}

    score = 0.0
    details: dict = {}

    if observation.price_ending in _LATE_ENDINGS:
        score += 3
        details["late_ending"] = {"weight": 3, "value": observation.price_ending}

    earliest = _earliest_clearance_at(session, sku.sku)
    if earliest is not None:
        now = datetime.now(UTC)
        earliest_aware = earliest if earliest.tzinfo else earliest.replace(tzinfo=UTC)
        days = (now - earliest_aware).total_seconds() / 86400.0
        if days > 70:
            score += 2
            details["aged_clearance"] = {"weight": 2, "days_since_first_clearance": days}

    if observation.inventory_status == "limited" and observation.bay is None:
        score += 2
        details["limited_no_bay"] = {"weight": 2}

    if _has_recent_national(session, sku.sku, within_days=14):
        score += 4
        details["national_penny_match"] = {"weight": 4, "within_days": 14}

    if observation.inventory_status == "no_home":
        score += 1
        details["no_home"] = {"weight": 1}

    return score, details
