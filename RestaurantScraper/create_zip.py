"""
Run this script ONCE to create GitHub_Task2.zip on your Desktop.
Double-click this file or run: python create_zip.py
"""
import os
import zipfile

desktop = os.path.dirname(os.path.abspath(__file__))
zip_path = os.path.join(desktop, "..", "GitHub_Task2.zip")
zip_path = os.path.abspath(zip_path)

INCLUDE = [
    "config/config.yaml",
    "src/__init__.py",
    "src/logger_setup.py",
    "src/data_loader.py",
    "src/menu_scraper.py",
    "src/links_scraper.py",
    "src/validator.py",
    "src/output_handler.py",
    "main.py",
    "requirements.txt",
    "README.md",
]

with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
    for rel in INCLUDE:
        full = os.path.join(desktop, rel)
        if os.path.exists(full):
            zf.write(full, rel)
            print(f"  Added: {rel}")
        else:
            print(f"  MISSING: {rel}")

print(f"\nDone! ZIP created at:\n{zip_path}")
input("\nPress Enter to close...")
