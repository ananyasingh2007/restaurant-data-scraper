"""
data_loader.py
--------------
Loads county-wise Google Places datasets from ZIP files.
Each ZIP contains CSV/JSON files with restaurant records including place_id.
"""
import os
import zipfile
import json
import pandas as pd
from src.logger_setup import setup_logger

logger = setup_logger(__name__)


def load_all_zips(zip_folder: str) -> list[dict]:
    """
    Read all ZIP files from zip_folder, extract restaurant records.
    Returns a flat list of dicts, each with at minimum: place_id, name, address, city, state.
    """
    all_records = []
    zip_files = [f for f in os.listdir(zip_folder) if f.endswith(".zip")]

    if not zip_files:
        logger.warning(f"No ZIP files found in: {zip_folder}")
        return []

    for zip_name in zip_files:
        zip_path = os.path.join(zip_folder, zip_name)
        logger.info(f"Loading ZIP: {zip_name}")
        try:
            records = _extract_zip(zip_path)
            logger.info(f"  → {len(records)} records from {zip_name}")
            all_records.extend(records)
        except Exception as e:
            logger.error(f"Failed to load {zip_name}: {e}")

    logger.info(f"Total records loaded: {len(all_records)}")
    return all_records


def _extract_zip(zip_path: str) -> list[dict]:
    """Extract and parse all CSV/JSON files inside a ZIP."""
    records = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            if name.endswith(".csv"):
                with zf.open(name) as f:
                    df = pd.read_csv(f, dtype=str).fillna("")
                    records.extend(_normalize_df(df))
            elif name.endswith(".json"):
                with zf.open(name) as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        records.extend([_normalize_record(r) for r in data])
                    elif isinstance(data, dict):
                        records.append(_normalize_record(data))
    return records


def _normalize_df(df: pd.DataFrame) -> list[dict]:
    """Normalize a DataFrame to standard record dicts."""
    normalized = []
    for _, row in df.iterrows():
        normalized.append(_normalize_record(row.to_dict()))
    return normalized


def _normalize_record(raw: dict) -> dict:
    """Map various field name conventions to standard field names."""
    def get(*keys):
        for k in keys:
            v = raw.get(k, raw.get(k.lower(), raw.get(k.upper(), "")))
            if v:
                return str(v).strip()
        return ""

    return {
        "place_id":   get("place_id", "placeId", "place id"),
        "name":       get("name", "business_name", "shop_name", "title"),
        "address":    get("formatted_address", "address", "street_address"),
        "city":       get("city", "locality"),
        "state":      get("state", "administrative_area_level_1"),
        "phone":      get("phone", "formatted_phone_number"),
        "website":    get("website", "url"),
        "types":      get("types", "category"),
        "rating":     get("rating"),
        "lat":        get("lat", "latitude"),
        "lng":        get("lng", "longitude"),
    }
