#!/usr/bin/env python3
"""
ETL-скрипт очистки датасета грузоперевозок.
Использование: python clean_dataset.py [--anonymize]
"""

import pandas as pd
import numpy as np
from datetime import datetime
import re
import sys
import io
import json
import os
import argparse

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(SCRIPT_DIR)
DATA_PATH = os.path.join(BASE_DIR, "data", "raw", "trips_data.csv")
OUTPUT_PATH = os.path.join(BASE_DIR, "data", "processed", "trips_cleaned.csv")
PROCESSED_DIR = os.path.join(BASE_DIR, "data", "processed")
REFS_DIR = os.path.join(PROCESSED_DIR, "references")

CSV_COLUMN_MAPPING = {
    'id': 'trip_id',
    'datetime': 'timestamp',
    'fio': 'driver_name',
    'gosnomer1': 'vehicle_number',
    'gosnomer2': 'trailer',
    'cargo': 'cargo_type',
    'point_from': 'origin',
    'point_to': 'destination',
    'brutto': 'gross_weight',
    'tare': 'tare_weight',
    'netto': 'net_weight',
}


def load_mapping(filename):
    path = os.path.join(PROCESSED_DIR, filename)
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            mapping = json.load(f)
        print(f"Загружен {filename}: {len(mapping)} записей")
        return mapping
    return {}


DRIVER_NAME_MAPPING = load_mapping("driver_name_mapping.json")
VEHICLE_NUMBER_MAPPING = load_mapping("vehicle_number_mapping.json")
CARGO_TYPE_MAPPING = load_mapping("cargo_type_mapping.json")
LOCATION_MAPPING = load_mapping("location_mapping.json")


def normalize_driver_name(name):
    if pd.isna(name) or name == '':
        return None
    if name in DRIVER_NAME_MAPPING:
        return DRIVER_NAME_MAPPING[name]
    name = ' '.join(name.split())
    name = name.replace(',', '.')
    name = re.sub(r'\.+', '.', name)
    name = name.rstrip('.')
    name = re.sub(r'\s+\.', '.', name)
    return name


def normalize_vehicle_number(number):
    if pd.isna(number):
        return None
    number = number.upper()
    number = ' '.join(number.split())
    if number in VEHICLE_NUMBER_MAPPING:
        return VEHICLE_NUMBER_MAPPING[number]
    return number


def normalize_cargo_type(cargo):
    if pd.isna(cargo) or cargo == '':
        return None
    if cargo in CARGO_TYPE_MAPPING:
        return CARGO_TYPE_MAPPING[cargo]
    return cargo


def normalize_location(loc):
    if pd.isna(loc) or loc == '':
        return None
    if loc in LOCATION_MAPPING:
        return LOCATION_MAPPING[loc]
    return loc


def load_dataset():
    print("Загрузка CSV...")
    df = pd.read_csv(DATA_PATH, sep=';', encoding='utf-8-sig', quotechar='"')
    df = df.rename(columns=CSV_COLUMN_MAPPING)

    for col in ['gross_weight', 'tare_weight', 'net_weight']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce') / 1000.0

    return df


def anonymize_driver_names(df):
    print("\nОбезличивание ФИО...")
    unique_names = df['driver_name'].dropna().unique()
    unique_names = sorted([n for n in unique_names if n != 'НЕИЗВЕСТЕН'])

    anonymize_mapping = {name: f"Водитель {i}" for i, name in enumerate(unique_names, 1)}
    anonymize_mapping['НЕИЗВЕСТЕН'] = 'Водитель 0'

    df['driver_name'] = df['driver_name'].map(lambda x: anonymize_mapping.get(x, x))
    df['driver_name_original'] = df['driver_name_original'].map(
        lambda x: anonymize_mapping.get(DRIVER_NAME_MAPPING.get(x, x), x) if pd.notna(x) else x
    )

    print(f"  Обезличено {len(anonymize_mapping)} водителей")
    return df, anonymize_mapping


def clean_dataset(anonymize=False):
    print("=" * 60)
    print("ОЧИСТКА ДАТАСЕТА")
    print("=" * 60)

    df = load_dataset()
    print(f"Загружено: {len(df):,} записей")
    initial_count = len(df)

    df['timestamp'] = pd.to_datetime(df['timestamp'])

    # Удаление некорректных записей
    print("\nУдаление некорректных записей...")

    invalid_id = pd.isna(df['trip_id']) | (df['trip_id'] <= 0)
    print(f"  Некорректный trip_id: {invalid_id.sum()}")
    df = df[~invalid_id]
    df['trip_id'] = df['trip_id'].astype(int)

    zero_weight = df['net_weight'] <= 0
    print(f"  Нулевой/отрицательный вес: {zero_weight.sum()}")
    df = df[~zero_weight]

    zero_tare = df['tare_weight'] <= 0
    print(f"  Нулевая тара: {zero_tare.sum()}")
    df = df[~zero_tare]

    df['calc_net'] = df['gross_weight'] - df['tare_weight']
    df['net_diff'] = abs(df['net_weight'] - df['calc_net'])
    weight_mismatch = df['net_diff'] > 1
    print(f"  Расхождение net_weight > 1 т: {weight_mismatch.sum()}")
    df = df[~weight_mismatch]

    very_low_weight = df['net_weight'] < 5
    print(f"  Вес < 5 т (подозрительные): {very_low_weight.sum()}")
    df['suspicious'] = very_low_weight

    df = df.drop(columns=['calc_net', 'net_diff'])
    print(f"Удалено записей: {initial_count - len(df)}")

    # Нормализация
    print("\nНормализация данных...")

    unique_before = df['driver_name'].nunique()
    df['driver_name_original'] = df['driver_name']
    df['driver_name'] = df['driver_name'].apply(normalize_driver_name)
    print(f"  Водители: {unique_before} -> {df['driver_name'].nunique()}")

    unique_before = df['vehicle_number'].nunique()
    df['vehicle_number'] = df['vehicle_number'].apply(normalize_vehicle_number)
    print(f"  ТС: {unique_before} -> {df['vehicle_number'].nunique()}")

    unique_before = df['cargo_type'].nunique()
    df['cargo_type'] = df['cargo_type'].apply(normalize_cargo_type)
    print(f"  Типы грузов: {unique_before} -> {df['cargo_type'].nunique()}")

    df['origin'] = df['origin'].apply(normalize_location)
    df['destination'] = df['destination'].apply(normalize_location)
    df = df.drop(columns=['trailer'])

    # Обработка пропусков
    df.loc[df['driver_name'].isna(), 'driver_name'] = 'НЕИЗВЕСТЕН'
    df.loc[df['cargo_type'].isna(), 'cargo_type'] = 'НЕ УКАЗАН'

    # Производные поля
    df['date'] = df['timestamp'].dt.date
    df['hour'] = df['timestamp'].dt.hour
    df['day_of_week'] = df['timestamp'].dt.dayofweek
    df['month'] = df['timestamp'].dt.month
    df['week'] = df['timestamp'].dt.isocalendar().week
    df['shift'] = df['hour'].apply(lambda h: 'day' if 8 <= h < 20 else 'night')

    # Обезличивание
    anonymize_mapping = None
    if anonymize:
        df, anonymize_mapping = anonymize_driver_names(df)

    # Итоги
    print("\n" + "=" * 60)
    print(f"Исходных: {initial_count:,}, после очистки: {len(df):,}")
    print(f"Водителей: {df['driver_name'].nunique()}, ТС: {df['vehicle_number'].nunique()}")
    print("=" * 60)

    return df, anonymize_mapping


def create_reference_tables(df, anonymize_mapping=None):
    print("\nСоздание справочников...")

    # Водители
    drivers = df[['driver_name', 'driver_name_original']].drop_duplicates()
    drivers = drivers.groupby('driver_name')['driver_name_original'].apply(list).reset_index()
    drivers.columns = ['name', 'original_variants']
    drivers['id'] = range(1, len(drivers) + 1)

    # ТС (max_load = P95)
    vehicles = df.groupby('vehicle_number').agg({
        'tare_weight': 'median',
        'net_weight': lambda x: x.quantile(0.95)
    }).reset_index()
    vehicles.columns = ['reg_number', 'typical_tare', 'max_load']
    vehicles['id'] = range(1, len(vehicles) + 1)
    vehicles['vehicle_class'] = vehicles['max_load'].apply(
        lambda x: 'heavy' if x > 40 else ('medium' if x >= 30 else 'light')
    )
    vehicles['typical_tare'] = vehicles['typical_tare'].round(2)
    vehicles['max_load'] = vehicles['max_load'].round(2)

    # Типы грузов
    cargo_types = df['cargo_type'].value_counts().reset_index()
    cargo_types.columns = ['name', 'count']
    cargo_types['id'] = range(1, len(cargo_types) + 1)

    # Локации
    origins = df['origin'].dropna().unique()
    destinations = df['destination'].dropna().unique()
    all_locations = list(set(list(origins) + list(destinations)))

    locations = pd.DataFrame({'name': all_locations})
    locations['id'] = range(1, len(locations) + 1)

    def get_location_type(name):
        if pd.isna(name):
            return 'unknown'
        name_lower = name.lower()
        if any(x in name_lower for x in ['экг', 'эк ', 'эк450', 'hyundai']):
            return 'excavator'
        elif 'скл' in name_lower:
            return 'warehouse'
        return 'other'

    def get_elevation(name):
        if pd.isna(name):
            return None
        match = re.search(r'([+-]?\d+)\s*м', name)
        return int(match.group(1)) if match else None

    locations['location_type'] = locations['name'].apply(get_location_type)
    locations['elevation'] = locations['name'].apply(get_elevation)

    print(f"  Водителей: {len(drivers)}, ТС: {len(vehicles)}, локаций: {len(locations)}")

    return {
        'drivers': drivers,
        'vehicles': vehicles,
        'cargo_types': cargo_types,
        'locations': locations
    }


def main():
    parser = argparse.ArgumentParser(description='Очистка датасета')
    parser.add_argument('--anonymize', action='store_true', help='Обезличить ФИО')
    args = parser.parse_args()

    df, anonymize_mapping = clean_dataset(anonymize=args.anonymize)

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    df.to_csv(OUTPUT_PATH, index=False, encoding='utf-8-sig')
    print(f"\nСохранено: {OUTPUT_PATH}")

    refs = create_reference_tables(df, anonymize_mapping)

    os.makedirs(REFS_DIR, exist_ok=True)
    for name, table in refs.items():
        path = os.path.join(REFS_DIR, f"{name}.csv")
        table.to_csv(path, index=False, encoding='utf-8-sig')
        print(f"Сохранено: {path}")

    print("\nГотово.")


if __name__ == "__main__":
    main()
