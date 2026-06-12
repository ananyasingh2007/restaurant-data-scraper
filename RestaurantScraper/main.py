"""
main.py - Task 2: Restaurant Data Scraper entry point.

Usage:
    python main.py                        # uses config/config.yaml
    python main.py --input data/          # custom ZIP folder
    python main.py --check-urls           # verify URLs are active (slow)
    python main.py --dry-run              # load input only, no scraping

Pipeline:
    1. Load config
    2. Load all county ZIP files → flat list of restaurant records
    3. For each restaurant:
       a. Find Uber Eats / DoorDash / Grubhub links (verified)
       b. Scrape menu from those links / website
    4. Deduplicate + validate
    5. Write main output Excel (Menu + External Shop Links sheets)
    6. Write missing data report Excel
"""
import os
import sys
import time
import argparse
import yaml

from src.data_loader    import load_all_zips
from src.links_scraper  import LinksScraper
from src.menu_scraper   import MenuScraper
from src.validator      import (deduplicate_menu, deduplicate_links,
                                validate_menu_item, validate_link_record)
from src.output_handler import write_main_output, write_missing_report
from src.logger_setup   import setup_logger

logger = setup_logger("main")


def parse_args():
    p = argparse.ArgumentParser(description="Task 2 - Restaurant Data Scraper")
    p.add_argument("--config",     default="config/config.yaml")
    p.add_argument("--input",      default=None, help="Folder with county ZIP files")
    p.add_argument("--output-dir", default=None)
    p.add_argument("--check-urls", action="store_true", help="Verify URLs are live (slow)")
    p.add_argument("--dry-run",    action="store_true", help="Load input only, no scraping")
    return p.parse_args()


def load_config(path: str) -> dict:
    if not os.path.exists(path):
        logger.error(f"Config not found: {path}")
        sys.exit(1)
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def run(config: dict, check_urls: bool = False, dry_run: bool = False):
    zip_folder  = config["input_zip_folder"]
    output_dir  = config["output_dir"]
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(config.get("logs_dir", "logs"), exist_ok=True)

    # ---- Step 1: Load records ----
    records = load_all_zips(zip_folder)
    if not records:
        logger.error("No records loaded. Check your data/ folder contains county ZIP files.")
        sys.exit(1)

    if dry_run:
        logger.info(f"Dry run: {len(records)} records found. Exiting.")
        return

    links_scraper = LinksScraper(config)
    menu_scraper  = MenuScraper(config)

    all_menu_items:  list[dict] = []
    all_link_records: list[dict] = []
    all_errors:       list[dict] = []

    total = len(records)
    logger.info(f"Processing {total} restaurant records...")

    # ---- Step 2: Process each restaurant ----
    for idx, place in enumerate(records, 1):
        name     = place.get("name", f"Record {idx}")
        place_id = place.get("place_id", "")
        logger.info(f"[{idx}/{total}] {name}")

        if not place_id:
            all_errors.append({"Shop Name": name, "Shop Code": "", "Place ID": "",
                                "Failure Reason": "Missing place_id — skipped"})
            continue

        try:
            # 2a. Find platform links
            links = links_scraper.get_links(place)
            ue_url = links.get("ubereats", "")
            dd_url = links.get("doordash", "")
            gh_url = links.get("grubhub", "")

            link_rec = {
                "Shop Name":      name,
                "Shop Code":      place_id,
                "Uber Eats Link": ue_url,
                "DoorDash Link":  dd_url,
            }
            ok, issue = validate_link_record(link_rec)
            if ok:
                all_link_records.append(link_rec)
            if issue and "No platform" in issue:
                all_errors.append({"Shop Name": name, "Shop Code": place_id,
                                   "Place ID": place_id,
                                   "Failure Reason": "No ordering platform links found"})

            # 2b. Scrape menu
            items = menu_scraper.get_menu(place, ue_url, dd_url)
            valid_items = []
            for item in items:
                ok2, reason = validate_menu_item(item)
                if ok2:
                    valid_items.append(item)
                else:
                    logger.debug(f"Invalid menu item: {reason}")

            if valid_items:
                all_menu_items.extend(valid_items)
            else:
                all_errors.append({"Shop Name": name, "Shop Code": place_id,
                                   "Place ID": place_id,
                                   "Failure Reason": "Menu information not found"})

        except Exception as exc:
            logger.error(f"Error processing '{name}': {exc}", exc_info=True)
            all_errors.append({"Shop Name": name, "Shop Code": place_id,
                               "Place ID": place_id,
                               "Failure Reason": f"Processing error: {exc}"})

        time.sleep(config.get("request", {}).get("rate_limit_delay", 2))

    # ---- Step 3: Deduplicate ----
    all_menu_items, _ = deduplicate_menu(all_menu_items)
    all_link_records, _ = deduplicate_links(all_link_records)

    # ---- Step 4: Optional URL check ----
    if check_urls:
        from src.links_scraper import LinksScraper
        logger.info("Verifying URLs are active...")
        for rec in all_link_records:
            for key in ("Uber Eats Link", "DoorDash Link"):
                url = rec.get(key, "")
                if url and not LinksScraper.is_active(url):
                    logger.warning(f"Inactive URL removed: {url}")
                    rec[key] = ""

    # ---- Step 5: Write outputs ----
    main_path = os.path.join(output_dir, config.get("output_filename", "restaurant_data_output.xlsx"))
    miss_path = os.path.join(output_dir, config.get("missing_report_filename", "missing_data_report.xlsx"))

    write_main_output(all_menu_items, all_link_records, main_path)
    write_missing_report(all_errors, miss_path)

    # ---- Summary ----
    logger.info("=" * 60)
    logger.info("DONE")
    logger.info(f"  Records processed   : {total}")
    logger.info(f"  Menu items collected: {len(all_menu_items)}")
    logger.info(f"  Link records        : {len(all_link_records)}")
    logger.info(f"  Errors / missing    : {len(all_errors)}")
    logger.info(f"  Main output         : {main_path}")
    logger.info(f"  Missing report      : {miss_path}")
    logger.info("=" * 60)


if __name__ == "__main__":
    args   = parse_args()
    config = load_config(args.config)
    if args.input:      config["input_zip_folder"] = args.input
    if args.output_dir: config["output_dir"]        = args.output_dir
    run(config, check_urls=args.check_urls, dry_run=args.dry_run)
