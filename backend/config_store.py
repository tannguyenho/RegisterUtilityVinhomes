from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db_models import BookingConfigRecord
from backend.models import BookingConfig


def load_config(db: Session, user_id: int) -> BookingConfig:
    record = db.scalar(
        select(BookingConfigRecord).where(BookingConfigRecord.user_id == user_id)
    )
    if record is None:
        return BookingConfig()
    return BookingConfig(
        booking_date=record.booking_date,
        start_time=record.start_time,
        timezone=record.timezone,
        utility_id=record.utility_id,
        time_constraint_id=record.time_constraint_id,
        classify_id=record.classify_id,
        place_id=record.place_id,
        place_utility_id=record.place_utility_id,
        resident_ticket=record.resident_ticket,
        countdown_seconds=record.countdown_seconds,
    )


def save_config(db: Session, user_id: int, config: BookingConfig) -> BookingConfig:
    record = db.scalar(
        select(BookingConfigRecord).where(BookingConfigRecord.user_id == user_id)
    )
    if record is None:
        record = BookingConfigRecord(user_id=user_id)
        db.add(record)
    for field, value in config.model_dump().items():
        setattr(record, field, value)
    db.commit()
    return config
