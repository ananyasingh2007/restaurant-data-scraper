"""
links_scraper.py
----------------
Finds and verifies Uber Eats, DoorDash, and Grubhub URLs for each restaurant.

Strategy:
  1. SerpAPI Google search: site:ubereats.com "<name>" "<city>"
  2. SerpAPI Google search: site:doordash.com "<name>" "<city>"
  3. Direct HTTP verification of found URLs
  4. Business name + address cross-check before mapping
"""
import re
import time
import requests
from src.logger_setup import setup_logger

logger = setup_logger(__name__)

UBEREATS_DOMAIN  = "ubereats.com"
DOORDASH_DOMAIN  = "doordash.com"
GRUBHUB_DOMAIN   = "grubhub.com"

SERPAPI_URL = "https://serpapi.com/search"


class LinksScraper:
    """Finds ordering platform links for a restaurant, verifies they match."""

    def __init__(self, config: dict):
        self.serp_key = config.get("serp_api_key", "")
        self.timeout  = config.get("request", {}).get("timeout", 30)
        self.retries  = config.get("request", {}).get("max_retries", 3)
        self.delay    = config.get("request", {}).get("retry_delay", 3)
        self.rate_delay = config.get("request", {}).get("rate_limit_delay", 2)
        self.headers  = {"User-Agent": config.get("request", {}).get("user_agent", "Mozilla/5.0")}

    def get_links(self, place: dict) -> dict:
        """
        Return dict with keys: ubereats, doordash, grubhub (each a URL string or "").
        Verifies each link belongs to the correct business before returning.
        """
        name  = place.get("name", "")
        city  = place.get("city", "")
        state = place.get("state", "")
        addr  = place.get("address", "")

        result = {"ubereats": "", "doordash": "", "grubhub": ""}

        if not self.serp_key or self.serp_key == "YOUR_SERPAPI_KEY":
            logger.warning("SerpAPI key not configured — cannot search for platform links.")
            return result

        # Search each platform
        result["ubereats"] = self._find_link(
            name, city, state, addr, UBEREATS_DOMAIN
        )
        time.sleep(self.rate_delay)

        result["doordash"] = self._find_link(
            name, city, state, addr, DOORDASH_DOMAIN
        )
        time.sleep(self.rate_delay)

        result["grubhub"] = self._find_link(
            name, city, state, addr, GRUBHUB_DOMAIN
        )

        return result

    # ------------------------------------------------------------------
    def _find_link(self, name: str, city: str, state: str,
                   addr: str, domain: str) -> str:
        """Search SerpAPI for a platform link, verify it, return URL or ""."""
        query = f'site:{domain} "{name}" {city} {state}'
        params = {
            "engine": "google",
            "q": query,
            "api_key": self.serp_key,
            "num": 5,
        }

        for attempt in range(1, self.retries + 1):
            try:
                resp = requests.get(SERPAPI_URL, params=params, timeout=self.timeout)
                resp.raise_for_status()
                data = resp.json()
                break
            except Exception as e:
                logger.warning(f"SerpAPI attempt {attempt} failed for {domain}: {e}")
                if attempt < self.retries:
                    time.sleep(self.delay)
                data = {}

        candidates = []
        for result in data.get("organic_results", []):
            link = result.get("link", "")
            if domain in link:
                candidates.append(link)

        for url in candidates:
            if self._verify_link(url, name, addr):
                logger.info(f"Found {domain} link for '{name}': {url}")
                return url

        # Looser search if strict search found nothing
        if not candidates:
            query2 = f'site:{domain} {name} {city}'
            params["q"] = query2
            try:
                resp2 = requests.get(SERPAPI_URL, params=params, timeout=self.timeout)
                resp2.raise_for_status()
                data2 = resp2.json()
                for result in data2.get("organic_results", []):
                    link = result.get("link", "")
                    if domain in link:
                        if self._verify_link(link, name, addr):
                            return link
            except Exception:
                pass

        return ""

    def _verify_link(self, url: str, expected_name: str, expected_addr: str) -> bool:
        """
        Fetch the platform page and verify business name/address match.
        Returns True if this URL belongs to the correct restaurant.
        """
        try:
            resp = requests.get(
                url, headers=self.headers, timeout=self.timeout, allow_redirects=True
            )
            if resp.status_code >= 400:
                return False

            page_text = resp.text.lower()

            # Name check: at least 60% of words in the name should appear on the page
            name_words = [w for w in re.sub(r"[^\w\s]", "", expected_name.lower()).split() if len(w) > 2]
            if not name_words:
                return True
            matches = sum(1 for w in name_words if w in page_text)
            if matches / len(name_words) < 0.6:
                logger.debug(f"Name mismatch for {url}: {matches}/{len(name_words)} words matched")
                return False

            # Address check: try to match street number or street name
            if expected_addr:
                addr_parts = expected_addr.lower().split()
                addr_matches = sum(1 for p in addr_parts[:3] if p in page_text)
                if addr_matches == 0:
                    logger.debug(f"Address mismatch for {url}")
                    return False

            return True
        except Exception as e:
            logger.debug(f"Verify failed for {url}: {e}")
            return False

    @staticmethod
    def is_active(url: str, timeout: int = 15) -> bool:
        """Return True if URL responds successfully."""
        if not url:
            return False
        try:
            r = requests.head(url, timeout=timeout, allow_redirects=True,
                              headers={"User-Agent": "Mozilla/5.0"})
            return r.status_code < 400
        except Exception:
            return False
