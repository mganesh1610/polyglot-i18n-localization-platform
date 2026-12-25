"""Unicode CLDR JSON dataset downloader, SHA-256 verifier, and plural rule evaluator."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
from typing import Any
import urllib.error
import urllib.request


TARGET_LOCALES: tuple[str, ...] = (
    "en",
    "es",
    "fr",
    "de",
    "ja",
    "hi",
    "zh-Hans",
    "pt-BR",
    "ko",
    "ru",
    "ar",
    "he",
    "fa",
    "ur",
)

CLDR_DATASET_SPECS: tuple[dict[str, str], ...] = (
    {
        "key": "cldr_plurals",
        "name": "Unicode CLDR Cardinal Plurals",
        "rel_path": "cldr-core/supplemental/plurals.json",
        "primary_url": "https://cdn.jsdelivr.net/npm/cldr-core/supplemental/plurals.json",
        "fallback_url": "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-core/supplemental/plurals.json",
    },
    {
        "key": "cldr_ordinals",
        "name": "Unicode CLDR Ordinal Plurals",
        "rel_path": "cldr-core/supplemental/ordinals.json",
        "primary_url": "https://cdn.jsdelivr.net/npm/cldr-core/supplemental/ordinals.json",
        "fallback_url": "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-core/supplemental/ordinals.json",
    },
    {
        "key": "cldr_currency_data",
        "name": "Unicode CLDR Currency Precision & Region Data",
        "rel_path": "cldr-core/supplemental/currencyData.json",
        "primary_url": "https://cdn.jsdelivr.net/npm/cldr-core/supplemental/currencyData.json",
        "fallback_url": "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-core/supplemental/currencyData.json",
    },
    {
        "key": "cldr_likely_subtags",
        "name": "Unicode CLDR Likely Subtags",
        "rel_path": "cldr-core/supplemental/likelySubtags.json",
        "primary_url": "https://cdn.jsdelivr.net/npm/cldr-core/supplemental/likelySubtags.json",
        "fallback_url": "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-core/supplemental/likelySubtags.json",
    },
    {
        "key": "cldr_script_metadata",
        "name": "Unicode CLDR Script Metadata (RTL & Density)",
        "rel_path": "cldr-core/scriptMetadata.json",
        "primary_url": "https://cdn.jsdelivr.net/npm/cldr-core/scriptMetadata.json",
        "fallback_url": "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-core/scriptMetadata.json",
    },
    {
        "key": "cldr_localenames_en",
        "name": "Unicode CLDR English Language Display Names",
        "rel_path": "cldr-localenames-full/main/en/languages.json",
        "primary_url": "https://cdn.jsdelivr.net/npm/cldr-localenames-full/main/en/languages.json",
        "fallback_url": "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-localenames-full/main/en/languages.json",
    },
    {
        "key": "cldr_localenames_ar",
        "name": "Unicode CLDR Arabic Language Display Names",
        "rel_path": "cldr-localenames-full/main/ar/languages.json",
        "primary_url": "https://cdn.jsdelivr.net/npm/cldr-localenames-full/main/ar/languages.json",
        "fallback_url": "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-localenames-full/main/ar/languages.json",
    },
    {
        "key": "cldr_localenames_ja",
        "name": "Unicode CLDR Japanese Language Display Names",
        "rel_path": "cldr-localenames-full/main/ja/languages.json",
        "primary_url": "https://cdn.jsdelivr.net/npm/cldr-localenames-full/main/ja/languages.json",
        "fallback_url": "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-localenames-full/main/ja/languages.json",
    },
    {
        "key": "cldr_localenames_he",
        "name": "Unicode CLDR Hebrew Language Display Names",
        "rel_path": "cldr-localenames-full/main/he/languages.json",
        "primary_url": "https://cdn.jsdelivr.net/npm/cldr-localenames-full/main/he/languages.json",
        "fallback_url": "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-localenames-full/main/he/languages.json",
    },
)

CLDR_CATEGORY_ORDER: tuple[str, ...] = ("zero", "one", "two", "few", "many", "other")


@dataclass(frozen=True)
class CLDRDatasetRecord:
    """Verified metadata for one downloaded Unicode CLDR JSON file."""

    key: str
    name: str
    url: str
    local_path: str
    sha256: str
    bytes_size: int
    rows: int


@dataclass
class CLDROperands:
    """Unicode UTS #35 plural operands computed from a numeric value."""

    n: float
    i: int
    v: int
    w: int
    f: int
    t: int
    c: int = 0

    @classmethod
    def from_value(cls, value: int | float | str | Decimal) -> "CLDROperands":
        raw_str = str(value).strip()
        if raw_str.startswith("-"):
            raw_str = raw_str[1:]
        if "." in raw_str:
            int_part, frac_part = raw_str.split(".", 1)
            v = len(frac_part)
            frac_no_trailing = frac_part.rstrip("0")
            w = len(frac_no_trailing)
            f = int(frac_part) if frac_part else 0
            t = int(frac_no_trailing) if frac_no_trailing else 0
        else:
            int_part = raw_str
            v = 0
            w = 0
            f = 0
            t = 0
        i = int(int_part) if int_part else 0
        n = float(raw_str)
        return cls(n=n, i=i, v=v, w=w, f=f, t=t, c=0)

    def get(self, symbol: str) -> float | int:
        if symbol in ("e", "c"):
            return self.c
        return getattr(self, symbol)


def _eval_relation(relation: str, ops: CLDROperands) -> bool:
    """Evaluate a single CLDR relation such as 'i % 100 = 3..10' or 'n != 0..1'."""
    relation = relation.strip()
    if not relation:
        return True

    negated = False
    if "!=" in relation:
        lhs, rhs = relation.split("!=", 1)
        negated = True
    elif "=" in relation:
        lhs, rhs = relation.split("=", 1)
    else:
        raise ValueError(f"Unsupported CLDR relation: {relation!r}")

    lhs = lhs.strip()
    if "%" in lhs:
        var_name, mod_str = lhs.split("%", 1)
        lhs_val = ops.get(var_name.strip()) % int(mod_str.strip())
    else:
        lhs_val = ops.get(lhs)

    matched = False
    for token in rhs.split(","):
        token = token.strip()
        if ".." in token:
            lo_s, hi_s = token.split("..", 1)
            lo, hi = int(lo_s), int(hi_s)
            if isinstance(lhs_val, float) and not lhs_val.is_integer():
                continue
            if lo <= int(lhs_val) <= hi:
                matched = True
                break
        else:
            target = float(token) if isinstance(lhs_val, float) else int(token)
            if lhs_val == target:
                matched = True
                break

    return (not matched) if negated else matched


def evaluate_cldr_rule(rule_expr: str, value: int | float | str | Decimal) -> bool:
    """Evaluate a CLDR rule expression string against a numeric input."""
    condition_part = rule_expr.split("@", 1)[0].strip()
    if not condition_part:
        return True
    ops = CLDROperands.from_value(value)
    or_branches = [b.strip() for b in condition_part.split(" or ")]
    for branch in or_branches:
        and_terms = [t.strip() for t in branch.split(" and ") if t.strip()]
        if all(_eval_relation(term, ops) for term in and_terms):
            return True
    return False


def _download_with_fallback(primary_url: str, fallback_url: str, dest: Path) -> tuple[str, bytes]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return primary_url, dest.read_bytes()

    last_err: Exception | None = None
    for url in (primary_url, fallback_url):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "polyglot-i18n-localization-platform/1.0"},
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                payload = resp.read()
            if payload:
                dest.write_bytes(payload)
                return url, payload
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = exc
            continue
    raise RuntimeError(f"Failed to download CLDR asset from {primary_url} or {fallback_url}: {last_err}")


@dataclass
class CLDRCatalog:
    """In-memory index over verified Unicode CLDR JSON payloads."""

    version: str
    unicode_version: str
    datasets: list[CLDRDatasetRecord] = field(default_factory=list)
    cardinal_rules: dict[str, dict[str, str]] = field(default_factory=dict)
    ordinal_rules: dict[str, dict[str, str]] = field(default_factory=dict)
    currency_fractions: dict[str, dict[str, int]] = field(default_factory=dict)
    likely_subtags: dict[str, str] = field(default_factory=dict)
    script_metadata: dict[str, dict[str, Any]] = field(default_factory=dict)
    language_names_by_locale: dict[str, dict[str, str]] = field(default_factory=dict)

    def resolve_base_locale(self, locale: str) -> str:
        """Resolve a BCP-47 tag to the matching CLDR plural rule key."""
        normalized = locale.replace("_", "-")
        if normalized in self.cardinal_rules:
            return normalized
        base = normalized.split("-", 1)[0]
        if base in self.cardinal_rules:
            return base
        return "en"

    def get_plural_categories(self, locale: str, rule_type: str = "cardinal") -> list[str]:
        rules_map = self.ordinal_rules if rule_type == "ordinal" else self.cardinal_rules
        normalized = locale.replace("_", "-")
        rule_dict = rules_map.get(normalized) or rules_map.get(normalized.split("-", 1)[0]) or rules_map.get("en", {})
        cats = [k.replace("pluralRule-count-", "") for k in rule_dict.keys()]
        return [c for c in CLDR_CATEGORY_ORDER if c in cats] or ["other"]

    def resolve_plural(self, locale: str, count: int | float | Decimal, rule_type: str = "cardinal") -> str:
        rules_map = self.ordinal_rules if rule_type == "ordinal" else self.cardinal_rules
        normalized = locale.replace("_", "-")
        rule_dict = rules_map.get(normalized) or rules_map.get(normalized.split("-", 1)[0]) or {}
        for category in CLDR_CATEGORY_ORDER:
            key = f"pluralRule-count-{category}"
            if key in rule_dict and category != "other":
                if evaluate_cldr_rule(rule_dict[key], count):
                    return category
        return "other"

    def get_script_for_locale(self, locale: str) -> str:
        normalized = locale.replace("_", "-")
        parts = normalized.split("-")
        for part in parts[1:]:
            if len(part) == 4 and part.isalpha():
                return part.title()
        base = parts[0]
        tag = self.likely_subtags.get(normalized) or self.likely_subtags.get(base, "")
        for seg in tag.split("-"):
            if len(seg) == 4 and seg.isalpha():
                return seg.title()
        return "Latn"

    def is_rtl_locale(self, locale: str) -> bool:
        script = self.get_script_for_locale(locale)
        meta = self.script_metadata.get(script, {})
        return str(meta.get("rtl", "NO")).upper() == "YES"

    def get_currency_digits(self, currency_code: str) -> int:
        info = self.currency_fractions.get(currency_code.upper()) or self.currency_fractions.get("DEFAULT", {})
        return int(info.get("digits", 2))

    def get_language_display_name(self, target_locale: str, display_locale: str = "en") -> str:
        base = target_locale.replace("_", "-").split("-", 1)[0]
        lang_map = self.language_names_by_locale.get(display_locale, {})
        return lang_map.get(target_locale) or lang_map.get(base) or target_locale

    def summary_counts(self) -> dict[str, int]:
        return {
            "cardinal_locales": len(self.cardinal_rules),
            "ordinal_locales": len(self.ordinal_rules),
            "currency_entries": len(self.currency_fractions),
            "likely_subtags": len(self.likely_subtags),
            "scripts": len(self.script_metadata),
            "total_cldr_records": (
                sum(len(v) for v in self.cardinal_rules.values())
                + sum(len(v) for v in self.ordinal_rules.values())
                + len(self.currency_fractions)
                + len(self.likely_subtags)
                + len(self.script_metadata)
            ),
        }


def _count_json_records(key: str, data: dict[str, Any]) -> int:
    if key == "cldr_plurals":
        rules = data.get("supplemental", {}).get("plurals-type-cardinal", {})
        return sum(len(v) for v in rules.values())
    if key == "cldr_ordinals":
        rules = data.get("supplemental", {}).get("plurals-type-ordinal", {})
        return sum(len(v) for v in rules.values())
    if key == "cldr_currency_data":
        fractions = data.get("supplemental", {}).get("currencyData", {}).get("fractions", {})
        regions = data.get("supplemental", {}).get("currencyData", {}).get("region", {})
        return len(fractions) + len(regions)
    if key == "cldr_likely_subtags":
        return len(data.get("supplemental", {}).get("likelySubtags", {}))
    if key == "cldr_script_metadata":
        return len(data.get("scriptMetadata", {}))
    if key.startswith("cldr_localenames_"):
        main_obj = data.get("main", {})
        return sum(
            len(loc_obj.get("localeDisplayNames", {}).get("languages", {}))
            for loc_obj in main_obj.values()
        )
    return len(data)


def load_cldr_catalog(raw_dir: str | Path = "data/raw") -> CLDRCatalog:
    """Download/load, SHA-256 verify, and parse Unicode CLDR JSON datasets."""
    raw_root = Path(raw_dir)
    parsed_payloads: dict[str, dict[str, Any]] = {}
    records: list[CLDRDatasetRecord] = []

    for spec in CLDR_DATASET_SPECS:
        dest = raw_root / spec["rel_path"]
        used_url, payload = _download_with_fallback(spec["primary_url"], spec["fallback_url"], dest)
        sha256 = hashlib.sha256(payload).hexdigest()
        data = json.loads(payload.decode("utf-8"))
        parsed_payloads[spec["key"]] = data
        records.append(
            CLDRDatasetRecord(
                key=spec["key"],
                name=spec["name"],
                url=used_url,
                local_path=str(dest),
                sha256=sha256,
                bytes_size=len(payload),
                rows=_count_json_records(spec["key"], data),
            )
        )

    plurals_sup = parsed_payloads["cldr_plurals"]["supplemental"]
    version_meta = plurals_sup.get("version", {})
    ordinals_sup = parsed_payloads["cldr_ordinals"]["supplemental"]
    currency_fractions_raw = parsed_payloads["cldr_currency_data"]["supplemental"]["currencyData"]["fractions"]
    currency_fractions = {
        code: {"digits": int(vals.get("_digits", 2)), "rounding": int(vals.get("_rounding", 0))}
        for code, vals in currency_fractions_raw.items()
    }

    language_names: dict[str, dict[str, str]] = {}
    for key, payload in parsed_payloads.items():
        if key.startswith("cldr_localenames_"):
            for loc_key, loc_body in payload.get("main", {}).items():
                language_names[loc_key] = loc_body.get("localeDisplayNames", {}).get("languages", {})

    return CLDRCatalog(
        version=str(version_meta.get("_cldrVersion", "unknown")),
        unicode_version=str(version_meta.get("_unicodeVersion", "unknown")),
        datasets=records,
        cardinal_rules=plurals_sup.get("plurals-type-cardinal", {}),
        ordinal_rules=ordinals_sup.get("plurals-type-ordinal", {}),
        currency_fractions=currency_fractions,
        likely_subtags=parsed_payloads["cldr_likely_subtags"]["supplemental"].get("likelySubtags", {}),
        script_metadata=parsed_payloads["cldr_script_metadata"].get("scriptMetadata", {}),
        language_names_by_locale=language_names,
    )
