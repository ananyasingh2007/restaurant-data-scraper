"""
validator.py - Validates menu items, links, and business matching.
"""
import re
import requests
from src.logger_setup import setup_logger

logger = setup_logger(__name__)


def deduplicate_menu(items: list[dict]) -> tuple[list[dict], int]:
    seen = set()
    unique, removed = [], 0
    for item in items:
        key = (item.get("Shop Code", ""), item.get("Name", "").lower().strip())
        if key in seen or not item.get("Name"):
            removed += 1
        else:
            seen.add(key)
            unique.append(item)
    if removed:
        logger.info(f"Removed {removed} duplicate menu items.")
    return unique, removed


def deduplicate_links(records: list[dict]) -> tuple[list[dict], int]:
    seen = set()
    unique, removed = [], 0
    for rec in records:
        key = rec.get("Shop Code", "")
        if key in seen:
            removed += 1
        else:
            seen.add(key)
            unique.append(rec)
    if removed:
        logger.info(f"Removed {removed} duplicate link records.")
    return unique, removed


def validate_menu_item(item: dict) -> tuple[bool, str]:
    if not item.get("Shop Name"):
        return False, "Missing Shop Name"
    if not item.get("Shop Code"):
        return False, "Missing Shop Code (place_id)"
    if not item.get("Name"):
        return False, "Missing menu item Name"
    price = item.get("Price", "")
    if price and not re.match(r"^\d+\.?\d*$", str(price)):
        return True, f"Price format unusual: {price}"
    return True, ""


def validate_link_record(rec: dict) -> tuple[bool, str]:
    if not rec.get("Shop Name"):
        return False, "Missing Shop Name"
    if not rec.get("Shop Code"):
        return False, "Missing Shop Code"
    if not rec.get("Uber Eats Link") and not rec.get("DoorDash Link"):
        return True, "No platform links found"
    return True, ""


def is_url_active(url: str, timeout: int = 10) -> bool:
    if not url:
        return False
    try:
        r = requests.head(url, timeout=timeout, allow_redirects=True,
                          headers={"User-Agent": "Mozilla/5.0"})
        return r.status_code < 400
    except Exception:
        try:
            r = requests.get(url, timeout=timeout, allow_redirects=True,
                             headers={"User-Agent": "Mozilla/5.0"})
            return r.status_code < 400
        except Exception:
            return False
