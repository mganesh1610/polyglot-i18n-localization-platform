"""Python ICU/CLDR locale formatting engine for numbers, currencies, dates, plurals, and RTL metadata."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Any

from .cldr_loader import CLDRCatalog, TARGET_LOCALES

LRI = "\u2066"  # Left-to-Right Isolate
PDI = "\u2069"  # Pop Directional Isolate

LOCALE_NUMBER_SPECS: dict[str, dict[str, str]] = {
    "en": {"group": ",", "decimal": "."},
    "es": {"group": ".", "decimal": ","},
    "fr": {"group": "\u202f", "decimal": ","},
    "de": {"group": ".", "decimal": ","},
    "ja": {"group": ",", "decimal": "."},
    "hi": {"group": ",", "decimal": "."},
    "zh-Hans": {"group": ",", "decimal": "."},
    "pt-BR": {"group": ".", "decimal": ","},
    "ko": {"group": ",", "decimal": "."},
    "ru": {"group": "\u00a0", "decimal": ","},
    "ar": {"group": ",", "decimal": "."},
    "he": {"group": ",", "decimal": "."},
    "fa": {"group": ",", "decimal": "."},
    "ur": {"group": ",", "decimal": "."},
}

CURRENCY_SYMBOLS: dict[str, str] = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "JPY": "¥",
    "INR": "₹",
    "KRW": "₩",
    "CNY": "¥",
    "BRL": "R$",
    "RUB": "₽",
    "SAR": "SAR ",
    "AED": "AED ",
    "ILS": "₪",
    "KWD": "KWD ",
    "BHD": "BHD ",
    "PKR": "Rs ",
    "IRR": "IRR ",
}

MONTH_NAMES: dict[str, tuple[str, ...]] = {
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    "es": ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"),
    "fr": ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."),
    "de": ("Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.", "Nov.", "Dez."),
    "pt-BR": ("jan.", "fev.", "mar.", "abr.", "mai.", "jun.", "jul.", "ago.", "set.", "out.", "nov.", "dez."),
    "ru": ("янв.", "февр.", "мар.", "апр.", "мая", "июня", "июля", "авг.", "сент.", "окт.", "нояб.", "дек."),
    "ar": ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"),
    "he": ("ינו׳", "פבר׳", "מרץ", "אפר׳", "מאי", "יוני", "יולי", "אוג׳", "ספט׳", "אוק׳", "נוב׳", "דצמ׳"),
    "fa": ("ژانویه", "فوریه", "مارس", "آوریل", "مه", "ژوئن", "ژوئیה", "اوت", "سپتامبر", "اکتبر", "נוوامبر", "دسامبر"),
    "ur": ("جنوری", "فروری", "مارچ", "اپریل", "مئی", "جون", "جولائی", "اگست", "ستمبر", "اکتوبر", "نومبر", "دسمبر"),
}

DEFAULT_CURRENCY_BY_LOCALE: dict[str, str] = {
    "en": "USD",
    "es": "EUR",
    "fr": "EUR",
    "de": "EUR",
    "ja": "JPY",
    "hi": "INR",
    "zh-Hans": "CNY",
    "pt-BR": "BRL",
    "ko": "KRW",
    "ru": "RUB",
    "ar": "SAR",
    "he": "ILS",
    "fa": "IRR",
    "ur": "PKR",
}

NATIVE_LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "es": "Español",
    "fr": "Français",
    "de": "Deutsch",
    "ja": "日本語",
    "hi": "हिन्दी",
    "zh-Hans": "简体中文",
    "pt-BR": "Português (Brasil)",
    "ko": "한국어",
    "ru": "Русский",
    "ar": "العربية",
    "he": "עברית",
    "fa": "فارسی",
    "ur": "اردو",
}


def wrap_ltr_isolate(token: str) -> str:
    """Wrap an embedded LTR token (SKU, Latin name, or price) with Unicode LRI/PDI isolates."""
    if token.startswith(LRI) and token.endswith(PDI):
        return token
    return f"{LRI}{token}{PDI}"


class LocaleEngine:
    """CLDR-backed locale formatter and bidirectional layout resolver."""

    def __init__(self, catalog: CLDRCatalog) -> None:
        self.catalog = catalog

    def get_direction(self, locale: str) -> str:
        return "rtl" if self.catalog.is_rtl_locale(locale) else "ltr"

    def get_locale_metadata(self, locale: str) -> dict[str, Any]:
        direction = self.get_direction(locale)
        return {
            "locale_code": locale,
            "language_name": self.catalog.get_language_display_name(locale, "en"),
            "native_name": NATIVE_LANGUAGE_NAMES.get(locale, locale),
            "script_code": self.catalog.get_script_for_locale(locale),
            "direction": direction,
            "is_rtl": direction == "rtl",
            "plural_categories": self.catalog.get_plural_categories(locale, "cardinal"),
            "default_currency": DEFAULT_CURRENCY_BY_LOCALE.get(locale, "USD"),
        }

    def list_supported_locales(self) -> list[dict[str, Any]]:
        return [self.get_locale_metadata(loc) for loc in TARGET_LOCALES]

    def resolve_plural(self, locale: str, count: int | float | Decimal, rule_type: str = "cardinal") -> str:
        return self.catalog.resolve_plural(locale, count, rule_type=rule_type)

    def format_number(self, locale: str, value: int | float | Decimal, decimals: int | None = None) -> str:
        spec = LOCALE_NUMBER_SPECS.get(locale, LOCALE_NUMBER_SPECS["en"])
        dec_val = Decimal(str(value))
        if decimals is not None:
            quant = Decimal("1") if decimals == 0 else Decimal(f"1.{'0' * decimals}")
            dec_val = dec_val.quantize(quant, rounding=ROUND_HALF_UP)

        sign = "-" if dec_val < 0 else ""
        abs_str = f"{abs(dec_val):f}"
        if "." in abs_str:
            int_part, frac_part = abs_str.split(".", 1)
            if decimals is None:
                frac_part = frac_part.rstrip("0")
        else:
            int_part, frac_part = abs_str, ""

        grouped = f"{int(int_part):,}".replace(",", spec["group"])
        if frac_part:
            return f"{sign}{grouped}{spec['decimal']}{frac_part}"
        return f"{sign}{grouped}"

    def format_currency(self, locale: str, amount: int | float | Decimal, currency_code: str) -> str:
        code = currency_code.upper()
        digits = self.catalog.get_currency_digits(code)
        formatted_num = self.format_number(locale, amount, decimals=digits)
        symbol = CURRENCY_SYMBOLS.get(code, f"{code} ")

        suffix_locales = {"fr", "de", "es", "ru"}
        if locale in suffix_locales and len(symbol.strip()) == 1:
            rendered = f"{formatted_num}\u00a0{symbol}"
        else:
            rendered = f"{symbol}{formatted_num}"

        if self.get_direction(locale) == "rtl":
            return wrap_ltr_isolate(rendered)
        return rendered

    def format_date(self, locale: str, iso_date: str | date | datetime) -> str:
        if isinstance(iso_date, datetime):
            dt = iso_date.date()
        elif isinstance(iso_date, date):
            dt = iso_date
        else:
            dt = date.fromisoformat(iso_date[:10])

        if locale == "ja":
            return f"{dt.year}年{dt.month}月{dt.day}日"
        if locale == "zh-Hans":
            return f"{dt.year}年{dt.month}月{dt.day}日"
        if locale == "ko":
            return f"{dt.year}년 {dt.month}월 {dt.day}일"
        if locale == "hi":
            return f"{dt.day:02d}/{dt.month:02d}/{dt.year}"

        months = MONTH_NAMES.get(locale, MONTH_NAMES["en"])
        mon = months[dt.month - 1]
        if locale == "en":
            return f"{mon} {dt.day}, {dt.year}"
        if locale in {"de", "ru"}:
            return f"{dt.day}. {mon} {dt.year}" if locale == "de" else f"{dt.day} {mon} {dt.year} г."
        return f"{dt.day} {mon} {dt.year}"

    def format_icu_message(
        self,
        locale: str,
        templates: dict[str, str] | str,
        params: dict[str, Any] | None = None,
        count_key: str = "count",
    ) -> str:
        params = dict(params or {})
        if isinstance(templates, str):
            template = templates
        else:
            count_val = params.get(count_key, 0)
            category = self.resolve_plural(locale, count_val)
            template = templates.get(category) or templates.get("other") or next(iter(templates.values()))

        is_rtl = self.get_direction(locale) == "rtl"

        def _replace(match: re.Match[str]) -> str:
            key = match.group(1)
            val = params.get(key, f"{{{key}}}")
            rendered = self.format_number(locale, val) if isinstance(val, (int, float, Decimal)) else str(val)
            if is_rtl and re.search(r"[A-Za-z0-9$€£¥₹]", rendered):
                return wrap_ltr_isolate(rendered)
            return rendered

        return re.sub(r"\{([a-zA-Z0-9_]+)\}", _replace, template)
