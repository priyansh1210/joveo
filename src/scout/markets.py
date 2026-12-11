"""Countries the Adzuna API covers, with the currency its salaries are quoted in."""

from __future__ import annotations

# code -> (country name, ISO-4217 currency of salaries returned by that endpoint)
SUPPORTED_COUNTRIES: dict[str, tuple[str, str]] = {
    "at": ("Austria", "EUR"),
    "au": ("Australia", "AUD"),
    "be": ("Belgium", "EUR"),
    "br": ("Brazil", "BRL"),
    "ca": ("Canada", "CAD"),
    "ch": ("Switzerland", "CHF"),
    "de": ("Germany", "EUR"),
    "es": ("Spain", "EUR"),
    "fr": ("France", "EUR"),
    "gb": ("United Kingdom", "GBP"),
    "in": ("India", "INR"),
    "it": ("Italy", "EUR"),
    "mx": ("Mexico", "MXN"),
    "nl": ("Netherlands", "EUR"),
    "nz": ("New Zealand", "NZD"),
    "pl": ("Poland", "PLN"),
    "sg": ("Singapore", "SGD"),
    "us": ("United States", "USD"),
    "za": ("South Africa", "ZAR"),
}


def is_supported(country_code: str | None) -> bool:
    return bool(country_code) and country_code.lower() in SUPPORTED_COUNTRIES


def supported_list() -> str:
    return ", ".join(f"{code} ({name})" for code, (name, _) in SUPPORTED_COUNTRIES.items())
