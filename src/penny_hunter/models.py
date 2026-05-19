from datetime import UTC, date, datetime

from sqlmodel import Field, SQLModel, UniqueConstraint


def _now() -> datetime:
    return datetime.now(UTC)


def _today() -> date:
    return datetime.now(UTC).date()


class Sku(SQLModel, table=True):
    __tablename__ = "skus"

    sku: str = Field(primary_key=True)
    upc: str | None = None
    item_id: str | None = Field(default=None, index=True)
    title: str | None = None
    brand: str | None = None
    category: str | None = Field(default=None, index=True)
    category_path: str | None = None
    unit_type: str | None = None
    unit_count: float | None = None
    first_seen_at: datetime = Field(default_factory=_now)


class Observation(SQLModel, table=True):
    __tablename__ = "observations"
    __table_args__ = (
        UniqueConstraint("sku", "store_id", "observed_date", name="uq_obs_sku_store_day"),
    )

    id: int | None = Field(default=None, primary_key=True)
    sku: str = Field(foreign_key="skus.sku", index=True)
    store_id: str = Field(index=True)
    price: float
    price_ending: str
    inventory_status: str | None = None
    bay: str | None = None
    aisle: str | None = None
    observed_at: datetime = Field(default_factory=_now, index=True)
    observed_date: date = Field(default_factory=_today, index=True)


class CategoryBaseline(SQLModel, table=True):
    __tablename__ = "category_baselines"

    category: str = Field(primary_key=True)
    unit_type: str = Field(primary_key=True)
    window_days: int = Field(primary_key=True)
    p50_ppu: float
    p10_ppu: float
    stddev_ppu: float
    observation_count: int
    computed_at: datetime = Field(default_factory=_now)


class Alert(SQLModel, table=True):
    __tablename__ = "alerts"

    id: int | None = Field(default=None, primary_key=True)
    sku: str = Field(foreign_key="skus.sku", index=True)
    store_id: str
    alert_type: str
    score: float
    details_json: str
    sent_at: datetime = Field(default_factory=_now, index=True)
    claimed_at: datetime | None = None


class NationalPenny(SQLModel, table=True):
    """Confirmed penny finds scraped from PennyCentral. Used as input to penny_score."""

    __tablename__ = "national_pennies"

    id: int | None = Field(default=None, primary_key=True)
    sku: str = Field(index=True)
    title: str | None = None
    state: str | None = None
    reported_at: datetime = Field(index=True)
    fetched_at: datetime = Field(default_factory=_now)
