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


def currency_for(country_code: str) -> str:
    return SUPPORTED_COUNTRIES[country_code.lower()][1]


# Pay-period detection. Adzuna usually annualises pay, but some postings carry raw hourly or monthly figures
# (seen live: GB care roles at 13.0, i.e. GBP/hour). A value below `hourly_max` is read as hourly, below
# `monthly_max` as monthly, otherwise as annual. Limits are per currency because pay levels differ: INR
# 600,000 is a normal *annual* salary, while BRL and MXN salaries are commonly quoted per month.
# shortcut: fixed thresholds misread extreme outliers (e.g. a 2,000 USD 'salary'); upgrade by reading the
# period from the description text if misreads show up in real briefs.
PERIOD_LIMITS: dict[str, tuple[float, float]] = {  # currency -> (hourly_max, monthly_max)
    "INR": (2_000, 150_000),
    "BRL": (500, 40_000),
    "MXN": (1_000, 150_000),
    "PLN": (500, 40_000),
    "ZAR": (1_000, 150_000),
}
DEFAULT_PERIOD_LIMITS = (200, 10_000)  # USD, GBP, EUR, CAD, AUD, NZD, SGD, CHF
HOURS_PER_YEAR = 2080  # 40 h x 52 weeks: the same factor Adzuna itself uses to annualise hourly pay


# Currencies whose salary figures from the jobs API can't be read as any one period, so they are not reported.
# Checked 2026-12-13: Singapore software engineer, nurse and accountant ads carried 960 to 3,120 (nearly all
# multiples of 12), while every other country returned annual figures (US software engineer median 230,000).
# Read as monthly that is SGD 11,500 to 37,000 a year, several times below real pay; the ad snippets quote no
# pay to check against. A wrong band is worse than none. shortcut: re-check if Adzuna fixes its SG feed.
UNREADABLE_PAY: dict[str, str] = {
    "SGD": "the jobs API's Singapore salary figures (mostly 960 to 3,120) match no pay period, "
    "so they cannot be converted reliably",
}


def period_limits(currency: str) -> tuple[float, float]:
    return PERIOD_LIMITS.get(currency, DEFAULT_PERIOD_LIMITS)
