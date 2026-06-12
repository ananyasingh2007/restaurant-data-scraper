# Task 2 — Restaurant Data Scraper

Automated pipeline that enriches county-wise Google Places restaurant datasets with:
- **Menu information** (item name, description, price) from Uber Eats, DoorDash, and official websites
- **Ordering platform links** (Uber Eats, DoorDash, Grubhub), verified to belong to the correct business

Primary key: `place_id` (from Google Places)

---

## Project Structure

```
RestaurantScraper/
├── config/
│   └── config.yaml          # API keys, paths, settings
├── data/                    # Place county ZIP files here
│   └── *.zip
├── src/
│   ├── __init__.py
│   ├── logger_setup.py      # Rotating file + console logger
│   ├── data_loader.py       # Reads and normalizes county ZIP datasets
│   ├── links_scraper.py     # Finds + verifies Uber Eats / DoorDash / Grubhub URLs
│   ├── menu_scraper.py      # Scrapes menu items from platforms and websites
│   ├── validator.py         # Deduplication and validation
│   └── output_handler.py   # Writes Excel output files
├── main.py                  # Entry point — run this
├── requirements.txt
└── README.md
```

---

## Setup

### 1. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 2. Get API Keys

- **SerpAPI**: Sign up at https://serpapi.com — needed to search Uber Eats / DoorDash / Grubhub
- Edit `config/config.yaml` and paste your key where it says `YOUR_SERPAPI_KEY`

### 3. Add your data

Place the county ZIP files in the `data/` folder. Each ZIP should contain CSV or JSON files with restaurant records. Required fields: `place_id`, `name`, `address`, `city`, `state`.

---

## Running

```bash
# Standard run (reads config/config.yaml)
python main.py

# Specify a custom data folder
python main.py --input path/to/your/zips/

# Verify all URLs are active (slower)
python main.py --check-urls

# Dry run — just load input, no scraping
python main.py --dry-run
```

---

## Output Files

Both files are saved in the `output/` folder.

### `restaurant_data_output.xlsx`

| Sheet | Columns |
|-------|---------|
| **Menu** | Shop Name, Shop Code, Name, Description, Price |
| **External Shop Links** | Shop Name, Shop Code, Uber Eats Link, DoorDash Link |

- `Shop Code` = `place_id` (primary key)
- Menu items are deduplicated by (Shop Code, item Name)
- Link records are deduplicated by Shop Code

### `missing_data_report.xlsx`

| Sheet | Contents |
|-------|----------|
| **Menu Not Found** | Restaurants where no menu data was found |
| **Ordering Links Not Found** | Restaurants with no platform ordering links |
| **Processing Errors** | Records that caused exceptions |

---

## Data Sources & Strategy

### Platform Links (`links_scraper.py`)
1. SerpAPI Google search: `site:ubereats.com "<restaurant name>" <city>`
2. Falls back to looser search if strict search finds nothing
3. Verifies each result by fetching the page and checking:
   - At least 60% of name words appear on the page
   - Street address or number matches

### Menu (`menu_scraper.py`)
Sources tried in order (stops when items found):
1. **Uber Eats** — JSON-LD structured data → HTML fallback
2. **DoorDash** — `__NEXT_DATA__` JSON extraction
3. **SerpAPI** — Google menu snippet
4. **Official website** — JSON-LD `Menu` or `Restaurant` schema

### Price Cleaning
- Strips currency symbols
- Converts cent values (e.g., `1299` → `12.99`) when value > 500

---

## Configuration (`config/config.yaml`)

```yaml
serp_api_key: "YOUR_SERPAPI_KEY"

input_zip_folder: "data/"
output_dir: "output/"
logs_dir: "logs/"

output_filename: "restaurant_data_output.xlsx"
missing_report_filename: "missing_data_report.xlsx"

request:
  timeout: 30
  max_retries: 3
  retry_delay: 3
  rate_limit_delay: 2
  user_agent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
```

---

## Logs

All activity is logged to `logs/restaurant_scraper.log` (rotating, max 10MB × 5 backups) and printed to the console.

---

## Notes

- Never maps platform URLs by name alone — always verifies against the actual business page
- All platform links include only verified, active URLs
- Missing data is tracked per restaurant with the reason, not silently dropped
