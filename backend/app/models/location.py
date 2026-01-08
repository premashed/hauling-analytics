from sqlalchemy import String, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime
from decimal import Decimal

from app.core.database import Base


class Location(Base):
    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    location_type: Mapped[str] = mapped_column(String(20), nullable=False)
    elevation: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    # Relationships
    trips_from: Mapped[list["Trip"]] = relationship(
        back_populates="origin",
        foreign_keys="Trip.origin_id"
    )
    trips_to: Mapped[list["Trip"]] = relationship(
        back_populates="destination",
        foreign_keys="Trip.destination_id"
    )

    def __repr__(self) -> str:
        return f"<Location {self.name}>"
