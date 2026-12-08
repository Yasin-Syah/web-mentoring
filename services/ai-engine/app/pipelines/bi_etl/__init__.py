"""Kimball Star Schema ETL package (AI417)."""

from sqlalchemy.orm import Session

from app.pipelines.bi_etl.fact_loader import load_weekly_facts
from app.pipelines.bi_etl.scd_handler import sync_dimensions


def sync_dw(db: Session) -> dict[str, int]:
    """Run full idempotent Kimball Star Schema ETL: dimensions (SCD Type 2) + verified facts."""
    dim_counts = sync_dimensions(db)
    fact_counts = load_weekly_facts(db)
    return {**dim_counts, **fact_counts}


__all__ = ["load_weekly_facts", "sync_dimensions", "sync_dw"]
