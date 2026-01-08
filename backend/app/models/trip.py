from sqlalchemy import String, Numeric, Boolean, ForeignKey, Index, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime
from decimal import Decimal

from app.core.database import Base


class Trip(Base):
    __tablename__ = "trips"

    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    trip_timestamp: Mapped[datetime] = mapped_column(nullable=False)

    driver_id: Mapped[int | None] = mapped_column(ForeignKey("drivers.id"))
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id"))
    cargo_type_id: Mapped[int | None] = mapped_column(ForeignKey("cargo_types.id"))
    origin_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    destination_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))

    gross_weight: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    tare_weight: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    net_weight: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)

    driver_name_original: Mapped[str | None] = mapped_column(String(100))
    is_suspicious: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    # FK-связи
    driver: Mapped["Driver | None"] = relationship(back_populates="trips")
    vehicle: Mapped["Vehicle | None"] = relationship(back_populates="trips")
    cargo_type: Mapped["CargoType | None"] = relationship(back_populates="trips")
    origin: Mapped["Location | None"] = relationship(
        back_populates="trips_from",
        foreign_keys=[origin_id]
    )
    destination: Mapped["Location | None"] = relationship(
        back_populates="trips_to",
        foreign_keys=[destination_id]
    )

    __table_args__ = (
        Index("idx_trips_timestamp", "trip_timestamp"),
        Index("idx_trips_driver_id", "driver_id"),
        Index("idx_trips_vehicle_id", "vehicle_id"),
        Index("idx_trips_timestamp_driver", "trip_timestamp", "driver_id"),
    )

    def __repr__(self) -> str:
        return f"<Trip {self.id} @ {self.trip_timestamp}>"
