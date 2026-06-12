"""
menu_scraper.py
---------------
Scrapes menu information (item name, description, price) from:
  1. Uber Eats  (via SerpAPI or direct search)
  2. DoorDash
  3. Grubhub
  4. Official restaurant website
"""
import re
import time
import requests
from bs4 import BeautifulSoup
from typing import Optional
from src.logger_setup import setup_logger

logger = setup_logger(__name__)


def _retry(func, retries=3, delay=3.0):
    for attempt in range(1, retries + 1):
        try:
            return func()
        except Exception as e:
            logger.warning(f"Attempt {attempt}/{retries} failed: {e}")
            if attempt < retries:
                time.sleep(delay)
    return None


def _get(url: str, headers: dict, timeout: int = 30) -> Optional[requests.Response]:
    try:
        r = requests.get(url, headers=headers, timeout=timeout)
        r.raise_for_status()
        return r
    except Exception as e:
        logger.debug(f"GET {url} failed: {e}")
        return None


class MenuScraper:
    """Collects menu items for a restaurant from multiple sources."""

    def __init__(self, config: dict):
        self.serp_key = config.get("serp_api_key", "")
        self.timeout = config.get("request", {}).get("timeout", 30)
        self.retries = config.get("request", {}).get("max_retries", 3)
        self.delay = config.get("request", {}).get("retry_delay", 3)
        self.rate_delay = config.get("request", {}).get("rate_limit_delay", 2)
        self.headers = {"User-Agent": config.get("request", {}).get("user_agent", "Mozilla/5.0")}

    def get_menu(self, place: dict, ubereats_url: str = "", doordash_url: str = "") -> list[dict]:
        """
        Try all sources in order, return deduplicated list of menu item dicts.
        Each dict: {shop_name, shop_code, name, description, price}
        """
        shop_name = place.get("name", "")
        shop_code = place.get("place_id", "")
        items = []

        # 1. Uber Eats
        if ubereats_url:
            items.extend(self._scrape_ubereats(ubereats_url, shop_name, shop_code))
            time.sleep(self.rate_delay)

        # 2. DoorDash
        if doordash_url and not items:
            items.extend(self._scrape_doordash(doordash_url, shop_name, shop_code))
            time.sleep(self.rate_delay)

        # 3. SerpAPI search for menu
        if not items and self.serp_key and self.serp_key != "YOUR_SERPAPI_KEY":
            items.extend(self._serpapi_menu(place, shop_name, shop_code))
            time.sleep(self.rate_delay)

        # 4. Official website
        if not items and place.get("website"):
            items.extend(self._scrape_website(place["website"], shop_name, shop_code))

        return self._deduplicate(items)

    # ------------------------------------------------------------------
    def _scrape_ubereats(self, url: str, shop_name: str, shop_code: str) -> list[dict]:
        """Scrape menu from an Uber Eats restaurant page."""
        logger.debug(f"Scraping Uber Eats: {url}")
        resp = _get(url, self.headers, self.timeout)
        if not resp:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")
        items = []

        # Uber Eats embeds JSON-LD or structured data
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                import json
                data = json.loads(script.string or "")
                if isinstance(data, dict) and data.get("@type") == "Restaurant":
                    menu = data.get("hasMenu", {})
                    for section in menu.get("hasMenuSection", []):
                        for item in section.get("hasMenuItem", []):
                            items.append({
                                "Shop Name": shop_name,
                                "Shop Code": shop_code,
                                "Name": item.get("name", "").strip(),
                                "Description": item.get("description", "").strip(),
                                "Price": self._clean_price(
                                    item.get("offers", {}).get("price", "")
                                ),
                            })
            except Exception:
                continue

        # Fallback: parse visible menu items
        if not items:
            for div in soup.find_all("div", {"data-testid": re.compile("menu-item")}):
                name_el = div.find("span", {"data-testid": "rich-text"})
                price_el = div.find("span", {"data-testid": "item-price"})
                if name_el:
                    items.append({
                        "Shop Name": shop_name,
                        "Shop Code": shop_code,
                        "Name": name_el.get_text(strip=True),
                        "Description": "",
                        "Price": self._clean_price(price_el.get_text(strip=True) if price_el else ""),
                    })
        logger.info(f"Uber Eats: {len(items)} items for {shop_name}")
        return items

    def _scrape_doordash(self, url: str, shop_name: str, shop_code: str) -> list[dict]:
        """Scrape menu from a DoorDash restaurant page."""
        logger.debug(f"Scraping DoorDash: {url}")
        resp = _get(url, self.headers, self.timeout)
        if not resp:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")
        items = []

        # DoorDash uses JSON in __NEXT_DATA__ script
        script = soup.find("script", id="__NEXT_DATA__")
        if script:
            try:
                import json
                data = json.loads(script.string or "")
                menus = self._dig(data, "menu", "menuCategories") or \
                        self._dig(data, "pageProps", "store", "menu", "categories") or []
                for cat in menus:
                    for item in cat.get("items", []):
                        items.append({
                            "Shop Name": shop_name,
                            "Shop Code": shop_code,
                            "Name": item.get("name", "").strip(),
                            "Description": item.get("description", "").strip(),
                            "Price": self._clean_price(str(item.get("price", ""))),
                        })
            except Exception:
                pass

        logger.info(f"DoorDash: {len(items)} items for {shop_name}")
        return items

    def _serpapi_menu(self, place: dict, shop_name: str, shop_code: str) -> list[dict]:
        """Use SerpAPI to find menu items via Google search."""
        query = f"{shop_name} {place.get('city', '')} menu site:ubereats.com OR site:doordash.com"
        params = {"engine": "google", "q": query, "api_key": self.serp_key, "num": 5}
        try:
            resp = requests.get("https://serpapi.com/search", params=params, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
            # Try to get featured snippet which often has menu info
            snippet = data.get("answer_box", {}).get("snippet", "")
            if snippet:
                return [{"Shop Name": shop_name, "Shop Code": shop_code,
                         "Name": snippet[:100], "Description": "", "Price": ""}]
        except Exception as e:
            logger.debug(f"SerpAPI menu search failed: {e}")
        return []

    def _scrape_website(self, url: str, shop_name: str, shop_code: str) -> list[dict]:
        """Scrape menu from official restaurant website."""
        logger.debug(f"Scraping website: {url}")
        resp = _get(url, self.headers, self.timeout)
        if not resp:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")
        items = []

        # Look for JSON-LD Menu schema
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                import json
                data = json.loads(script.string or "")
                if not isinstance(data, list):
                    data = [data]
                for obj in data:
                    if obj.get("@type") in ("Menu", "Restaurant"):
                        for section in obj.get("hasMenuSection", []) or \
                                       obj.get("hasMenu", {}).get("hasMenuSection", []):
                            for item in section.get("hasMenuItem", []):
                                items.append({
                                    "Shop Name": shop_name,
                                    "Shop Code": shop_code,
                                    "Name": item.get("name", "").strip(),
                                    "Description": item.get("description", "").strip(),
                                    "Price": self._clean_price(
                                        item.get("offers", {}).get("price", "")
                                    ),
                                })
            except Exception:
                continue

        logger.info(f"Website: {len(items)} items for {shop_name}")
        return items

    # ------------------------------------------------------------------
    @staticmethod
    def _clean_price(raw: str) -> str:
        if not raw:
            return ""
        raw = str(raw).strip()
        # Remove currency symbols, keep number format
        match = re.search(r"\d+\.?\d*", raw)
        if match:
            price = float(match.group())
            # If price looks like cents (e.g. 1299), convert
            if price > 500:
                price = price / 100
            return f"{price:.2f}"
        return raw

    @staticmethod
    def _deduplicate(items: list[dict]) -> list[dict]:
        seen = set()
        unique = []
        for item in items:
            key = (item["Shop Code"], item["Name"].lower().strip())
            if key not in seen and item["Name"]:
                seen.add(key)
                unique.append(item)
        return unique

    @staticmethod
    def _dig(data, *keys):
        for key in keys:
            if isinstance(data, dict):
                data = data.get(key)
            else:
                return None
        return data
