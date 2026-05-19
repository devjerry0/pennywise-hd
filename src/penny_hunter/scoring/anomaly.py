import statistics
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from sqlmodel import Session, select

from ..models import CategoryBaseline, Observation, Sku

ANOMALY_ALERT_THRESHOLD = 3.0


def anomaly_score(session: Session, sku: Sku, observation: Observation) -> tuple[float, dict]:
    if sku is None or observation is None:
        return 0.0, {}
    if not sku.category or not sku.unit_type or not sku.unit_count:
        return 0.0, {}

    baseline = session.get(CategoryBaseline, (sku.category, sku.unit_type, 90))
    if baseline is None or baseline.stddev_ppu in (0, None):
        return 0.0, {}

    ppu = observation.price / sku.unit_count
    sigma_below = (baseline.p50_ppu - ppu) / baseline.stddev_ppu

    if sigma_below >= 3 and baseline.observation_count >= 30:
        return sigma_below, {
            "ppu": ppu,
            "p50_ppu": baseline.p50_ppu,
            "stddev_ppu": baseline.stddev_ppu,
            "sigma_below": sigma_below,
            "observation_count": baseline.observation_count,
        }
    return 0.0, {}


def rebuild_baselines(session: Session, window_days: int = 90) -> int:
    cutoff = datetime.now(UTC) - timedelta(days=window_days)

    stmt = (
        select(Sku.category, Sku.unit_type, Sku.unit_count, Observation.price)
        .join(Observation, Observation.sku == Sku.sku)
        .where(Observation.observed_at >= cutoff)
        .where(Sku.category.is_not(None))
        .where(Sku.unit_type.is_not(None))
        .where(Sku.unit_count.is_not(None))
    )

    groups: dict[tuple[str, str], list[float]] = defaultdict(list)
    for category, unit_type, unit_count, price in session.exec(stmt):
        if not unit_count:
            continue
        groups[(category, unit_type)].append(price / unit_count)

    written = 0
    now = datetime.now(UTC)
    for (category, unit_type), ppus in groups.items():
        if len(ppus) < 30:
            continue
        p50 = statistics.median(ppus)
        stddev = statistics.stdev(ppus)
        p10 = statistics.quantiles(ppus, n=10)[0]

        existing = session.get(CategoryBaseline, (category, unit_type, window_days))
        if existing is None:
            session.add(
                CategoryBaseline(
                    category=category,
                    unit_type=unit_type,
                    window_days=window_days,
                    p50_ppu=p50,
                    p10_ppu=p10,
                    stddev_ppu=stddev,
                    observation_count=len(ppus),
                    computed_at=now,
                )
            )
        else:
            existing.p50_ppu = p50
            existing.p10_ppu = p10
            existing.stddev_ppu = stddev
            existing.observation_count = len(ppus)
            existing.computed_at = now
            session.add(existing)
        written += 1

    session.commit()
    return written
