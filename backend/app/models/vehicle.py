from sqlalchemy import String, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime
from decimal import Decimal

from app.core.database import Base


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(primary_key=True)
    reg_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    vehicle_class: Mapped[str] = mapped_column(String(10), nullable=False)
    typical_tare: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    max_load: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    # Relationships
    trips: Mapped[list["Trip"]] = relationship(back_populates="vehicle")

    def __repr__(self) -> str:
        return f"<Vehicle {self.reg_number}>"
