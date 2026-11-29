import os

WEBHOOK_URL = (
    os.environ.get(
        "SHADOW_SHEETS_WEBHOOK_URL",
        "https://script.google.com/macros/s/AKfycbz1QyvzPNpzP4ifUNmj6cp_gkAzuGop_hrpaN8-e7IWdkGonT4kW8KLSb-kIWTjukt2vQ/exec",
    )
    or ""
).strip()

WEBHOOK_TOKEN = (
    os.environ.get("SHADOW_SHEETS_TOKEN", "Titima20406080")
    or ""
).strip()