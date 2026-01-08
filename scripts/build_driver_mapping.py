#!/usr/bin/env python3
"""
Нормализация ФИО водителей.
Исправляет опечатки и объединяет однофамильцев по паттернам работы.
"""

import pandas as pd
import re
import json
import os
import sys
from collections import defaultdict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(SCRIPT_DIR)
DATA_PATH = os.path.join(BASE_DIR, "data", "raw", "trips_data.csv")
OUTPUT_PATH = os.path.join(BASE_DIR, "data", "processed", "driver_name_mapping.json")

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

# Ручные правила исправления опечаток в фамилиях
SURNAME_TYPOS = {
    'Бгаудинов': 'Багаудинов',
    'Айбиндер': 'Айнбиндер',
    'Метеюнас': 'Матеюнас',
    'Матеюнес': 'Матеюнас',
    'Джелалов': 'Джалалов',
    'Желудько': 'Жолудько',
    'Лысенгко': 'Лысенко',
    'Верушута': 'Вершута',
    'Колищук': 'Калищук',
    'Сидороенко': 'Сидоренко',
    'Лукеин': 'Лукин',
    'Рдеев': 'Рудеев',
    'Степаненако': 'Степаненко',
    'Шемелев': 'Щемелев',
}


def setup_encoding():
    if sys.platform == 'win32':
        sys.stdout.reconfigure(encoding='utf-8')


def normalize_basic(raw_name):
    """Базовая нормализация ФИО в формат 'Фамилия И.О.'"""
    if pd.isna(raw_name) or str(raw_name).strip() == '':
        return None

    name = str(raw_name).strip()
    name = name.replace('ё', 'е').replace('Ё', 'Е')
    name = re.sub(r'\([^)]*\)', '', name)

    # Если два водителя — берём первого
    double_match = re.match(r'^([А-Я][а-я]+\s+[А-Я][,.\s]+[А-Я]?[,.\s]*)\s+[А-Я][а-я]+', name)
    if double_match:
        name = double_match.group(1).strip()

    name = name.lstrip('.')

    for typo, correct in SURNAME_TYPOS.items():
        if typo in name:
            name = name.replace(typo, correct)

    name = ' '.join(name.split())
    name = name.replace(',,', '.').replace(', ', '.').replace(',', '.')
    name = re.sub(r'\.+', '.', name)
    name = re.sub(r'\s*\.\s*', '.', name)
    name = re.sub(r'([а-яё])([А-ЯЁ])', r'\1 \2', name)
    name = re.sub(r'([а-яё])\.([А-ЯЁ])', r'\1 .\2', name)

    parts = name.split()
    if len(parts) == 0:
        return None

    surname = parts[0]

    if len(parts) >= 2:
        initials_raw = ''.join(parts[1:])
        initials_letters = re.sub(r'[^А-ЯЁа-яё]', '', initials_raw).upper()

        if initials_letters:
            initials_formatted = '.'.join(initials_letters) + '.'
            name = f"{surname} {initials_formatted}"
        else:
            name = surname
    else:
        name = surname

    name = name.strip()
    if ' ' not in name:
        name = name.rstrip('.')

    return name


def extract_surname(name):
    if not name:
        return None
    return name.split()[0]


def detect_namesakes(df):
    """
    Обнаружение однофамильцев-дубликатов.
    Критерий: работали на одной машине в один день в одну смену.
    """
    print("\nАвтодетекция однофамильцев...")

    df = df.copy()
    df['driver_norm'] = df['driver_name'].apply(normalize_basic)
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df['date'] = df['timestamp'].dt.date
    df['hour'] = df['timestamp'].dt.hour

    def get_shift(hour):
        return 'day' if 8 <= hour < 20 else 'night'

    df['shift'] = df['hour'].apply(get_shift)
    df['vehicle_upper'] = df['vehicle_number'].str.upper().str.strip()

    drivers = df['driver_norm'].dropna().unique()
    surname_groups = defaultdict(list)

    for driver in drivers:
        surname = extract_surname(driver)
        if surname:
            surname_groups[surname].append(driver)

    detected_mapping = {}
    detection_evidence = {}

    for surname, group in surname_groups.items():
        if len(group) <= 1:
            continue

        driver_stats = {}
        for driver in group:
            driver_df = df[df['driver_norm'] == driver]
            driver_stats[driver] = {
                'count': len(driver_df),
                'vehicles': set(driver_df['vehicle_upper'].unique()),
                'work_keys': set(zip(driver_df['vehicle_upper'], driver_df['date'], driver_df['shift']))
            }

        group_sorted = sorted(group, key=lambda x: -driver_stats[x]['count'])

        for i, d1 in enumerate(group_sorted):
            for d2 in group_sorted[i+1:]:
                if d1 == d2:
                    continue

                overlap = driver_stats[d1]['work_keys'] & driver_stats[d2]['work_keys']
                common_vehicles = driver_stats[d1]['vehicles'] & driver_stats[d2]['vehicles']

                if overlap:
                    canonical = d1 if driver_stats[d1]['count'] >= driver_stats[d2]['count'] else d2
                    alias = d2 if canonical == d1 else d1

                    if alias not in detected_mapping:
                        detected_mapping[alias] = canonical
                        detection_evidence[alias] = {
                            'canonical': canonical,
                            'overlap_count': len(overlap),
                            'common_vehicles': common_vehicles,
                            'alias_count': driver_stats[alias]['count'],
                            'canonical_count': driver_stats[canonical]['count'],
                            'confidence': 'HIGH'
                        }

                elif common_vehicles and d2 not in detected_mapping:
                    canonical = d1 if driver_stats[d1]['count'] >= driver_stats[d2]['count'] else d2
                    alias = d2 if canonical == d1 else d1

                    if driver_stats[alias]['count'] < 50:
                        detected_mapping[alias] = canonical
                        detection_evidence[alias] = {
                            'canonical': canonical,
                            'overlap_count': 0,
                            'common_vehicles': common_vehicles,
                            'alias_count': driver_stats[alias]['count'],
                            'canonical_count': driver_stats[canonical]['count'],
                            'confidence': 'MEDIUM'
                        }

    high_conf = sum(1 for v in detection_evidence.values() if v['confidence'] == 'HIGH')
    med_conf = sum(1 for v in detection_evidence.values() if v['confidence'] == 'MEDIUM')
    print(f"  HIGH confidence: {high_conf}, MEDIUM: {med_conf}")

    return detected_mapping, detection_evidence


def normalize_driver_name(raw_name, initials_mapping):
    name = normalize_basic(raw_name)
    if name and name in initials_mapping:
        name = initials_mapping[name]
    return name


def load_dataset():
    print("Загрузка CSV...")
    df = pd.read_csv(DATA_PATH, sep=';', encoding='utf-8-sig', quotechar='"')
    df = df.rename(columns=CSV_COLUMN_MAPPING)

    for col in ['gross_weight', 'tare_weight', 'net_weight']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce') / 1000.0

    return df


def main():
    setup_encoding()

    print("=" * 50)
    print("НОРМАЛИЗАЦИЯ ФИО ВОДИТЕЛЕЙ")
    print("=" * 50)

    df = load_dataset()
    raw_names = df['driver_name'].dropna().unique()
    print(f"Уникальных сырых ФИО: {len(raw_names)}")

    auto_mapping, evidence = detect_namesakes(df)
    print(f"Автоматически обнаружено правил: {len(auto_mapping)}")

    mapping = {}
    for raw in raw_names:
        normalized = normalize_driver_name(raw, auto_mapping)
        if normalized:
            mapping[raw] = normalized

    unique_normalized = set(mapping.values())
    print(f"Уникальных после нормализации: {len(unique_normalized)}")

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(mapping, f, ensure_ascii=False, indent=2, sort_keys=True)
    print(f"Сохранено: {OUTPUT_PATH}")

    # Сохраняем evidence для аудита
    evidence_path = OUTPUT_PATH.replace('.json', '_evidence.json')
    evidence_serializable = {}
    for k, v in evidence.items():
        evidence_serializable[k] = {
            'canonical': v['canonical'],
            'overlap_count': v['overlap_count'],
            'common_vehicles': list(v['common_vehicles']),
            'alias_count': v['alias_count'],
            'canonical_count': v['canonical_count'],
            'confidence': v['confidence']
        }

    with open(evidence_path, 'w', encoding='utf-8') as f:
        json.dump(evidence_serializable, f, ensure_ascii=False, indent=2, sort_keys=True)
    print(f"Evidence: {evidence_path}")


if __name__ == "__main__":
    main()
