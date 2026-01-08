"""
Скрипт импорта данных из CSV в PostgreSQL.
Запуск: python -m app.services.import_data
"""

import asyncio
import csv
import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

DATA_DIR = Path("/app/data/processed")
REFERENCES_DIR = DATA_DIR / "references"


async def import_data(database_url: str):
    engine = create_async_engine(database_url, echo=False)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        # Водители
        print("Импорт водителей...")
        drivers_map = {}
        with open(REFERENCES_DIR / "drivers.csv", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                await session.execute(
                    text("""
                        INSERT INTO drivers (id, full_name, original_variants)
                        VALUES (:id, :full_name, :original_variants)
                        ON CONFLICT (id) DO NOTHING
                    """),
                    {
                        "id": int(row["id"]),
                        "full_name": row["name"],
                        "original_variants": row["original_variants"],
                    },
                )
                drivers_map[row["name"]] = int(row["id"])
        await session.commit()
        print(f"  {len(drivers_map)} водителей")

        # ТС
        print("Импорт ТС...")
        vehicles_map = {}
        with open(REFERENCES_DIR / "vehicles.csv", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                await session.execute(
                    text("""
                        INSERT INTO vehicles (id, reg_number, vehicle_class, typical_tare, max_load)
                        VALUES (:id, :reg_number, :vehicle_class, :typical_tare, :max_load)
                        ON CONFLICT (id) DO NOTHING
                    """),
                    {
                        "id": int(row["id"]),
                        "reg_number": row["reg_number"],
                        "vehicle_class": row["vehicle_class"],
                        "typical_tare": float(row["typical_tare"]) if row["typical_tare"] else None,
                        "max_load": float(row["max_load"]) if row["max_load"] else None,
                    },
                )
                vehicles_map[row["reg_number"]] = int(row["id"])
        await session.commit()
        print(f"  {len(vehicles_map)} ТС")

        # Типы груза
        print("Импорт типов груза...")
        cargo_map = {}
        with open(REFERENCES_DIR / "cargo_types.csv", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                name = row["name"]
                if "Щебень" in name or "Песок" in name:
                    category = "product"
                elif "НЕ УКАЗАН" in name:
                    category = "unknown"
                else:
                    category = "raw"

                await session.execute(
                    text("""
                        INSERT INTO cargo_types (id, name, category)
                        VALUES (:id, :name, :category)
                        ON CONFLICT (id) DO NOTHING
                    """),
                    {
                        "id": int(row["id"]),
                        "name": name,
                        "category": category,
                    },
                )
                cargo_map[name] = int(row["id"])
        await session.commit()
        print(f"  {len(cargo_map)} типов груза")

        # Локации
        print("Импорт локаций...")
        locations_map = {}
        with open(REFERENCES_DIR / "locations.csv", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                await session.execute(
                    text("""
                        INSERT INTO locations (id, name, location_type, elevation)
                        VALUES (:id, :name, :location_type, :elevation)
                        ON CONFLICT (id) DO NOTHING
                    """),
                    {
                        "id": int(row["id"]),
                        "name": row["name"],
                        "location_type": row["location_type"],
                        "elevation": float(row["elevation"]) if row["elevation"] else None,
                    },
                )
                locations_map[row["name"]] = int(row["id"])
        await session.commit()
        print(f"  {len(locations_map)} локаций")

        # Рейсы
        print("Импорт рейсов...")
        trips_file = DATA_DIR / "trips_cleaned.csv"
        batch_size = 1000
        total = 0

        with open(trips_file, encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            batch = []

            for row in reader:
                driver_id = drivers_map.get(row["driver_name"])
                vehicle_id = vehicles_map.get(row["vehicle_number"])
                cargo_id = cargo_map.get(row["cargo_type"])
                origin_id = locations_map.get(row["origin"]) if row["origin"] else None
                dest_id = locations_map.get(row["destination"]) if row["destination"] else None

                batch.append({
                    "external_id": int(row["trip_id"]),
                    "trip_timestamp": datetime.fromisoformat(row["timestamp"]),
                    "driver_id": driver_id,
                    "vehicle_id": vehicle_id,
                    "cargo_type_id": cargo_id,
                    "origin_id": origin_id,
                    "destination_id": dest_id,
                    "gross_weight": float(row["gross_weight"]),
                    "tare_weight": float(row["tare_weight"]),
                    "net_weight": float(row["net_weight"]),
                    "driver_name_original": row.get("driver_name_original", ""),
                    "is_suspicious": row.get("suspicious", "False") == "True",
                })

                if len(batch) >= batch_size:
                    await _insert_trips_batch(session, batch)
                    total += len(batch)
                    print(f"  {total} рейсов...")
                    batch = []

            if batch:
                await _insert_trips_batch(session, batch)
                total += len(batch)

        await session.commit()
        print(f"  Итого: {total} рейсов")

    await engine.dispose()
    print("Готово!")


async def _insert_trips_batch(session: AsyncSession, batch: list):
    for trip in batch:
        await session.execute(
            text("""
                INSERT INTO trips (
                    external_id, trip_timestamp, driver_id, vehicle_id,
                    cargo_type_id, origin_id, destination_id,
                    gross_weight, tare_weight, net_weight,
                    driver_name_original, is_suspicious
                )
                VALUES (
                    :external_id, :trip_timestamp, :driver_id, :vehicle_id,
                    :cargo_type_id, :origin_id, :destination_id,
                    :gross_weight, :tare_weight, :net_weight,
                    :driver_name_original, :is_suspicious
                )
                ON CONFLICT (external_id) DO NOTHING
            """),
            trip,
        )
    await session.commit()


if __name__ == "__main__":
    import sys
    sys.path.insert(0, "/app")

    from app.core.config import settings

    asyncio.run(import_data(settings.database_url))
