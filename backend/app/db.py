from __future__ import annotations

from contextlib import contextmanager

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.models import Base, VendorMaster


def make_engine(url: str):
    kwargs = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def session_scope():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(bind=None) -> None:
    """Create tables (no migrations needed for a fresh demo DB — see DECISIONS.md) and seed vendor master."""
    from app.demo.vendor_master import SEED_VENDORS

    bind = bind or engine
    Base.metadata.create_all(bind)
    with Session(bind) as db:
        if db.scalar(select(VendorMaster.id).limit(1)) is None:
            db.add_all(VendorMaster(**v) for v in SEED_VENDORS)
            db.commit()
