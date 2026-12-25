"""Automated pre-publish localization QA gates and HITL routing logic."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

from i18n_sdk.cldr_loader import CLDRCatalog

PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")
LRI = "\u2066"
FSI = "\u2068"
PDI = "\u2069"
LEGACY_BIDI_CONTROLS = ("\u202a", "\u202b", "\u202c", "\u202d", "\u202e")

LOCALE_EXPANSION_MULTIPLIERS: dict[str, float] = {
    "de": 1.15,
    "fr": 1.10,
    "es": 1.10,
    "ru": 1.15,
    "pt-BR": 1.10,
    "ar": 1.05,
    "he": 1.00,
    "fa": 1.05,
    "ur": 1.05,
    "hi": 1.05,
    "ja": 0.85,
    "ko": 0.85,
    "zh-Hans": 0.75,
    "en": 1.00,
}


@dataclass(frozen=True)
class QACheckResult:
    check_name: str
    passed: bool
    severity: str
    detail: str


@dataclass
class QAEvaluation:
    qa_score: float
    qa_passed: bool
    flags: list[str] = field(default_factory=list)
    checks: list[QACheckResult] = field(default_factory=list)
    recommended_status: str = "pending_review"


def extract_placeholders(text: str) -> set[str]:
    return set(PLACEHOLDER_RE.findall(text))


def _check_placeholder_parity(source_text: str, candidate_text: str) -> QACheckResult:
    src_vars = extract_placeholders(source_text)
    tgt_vars = extract_placeholders(candidate_text)
    missing = sorted(src_vars - tgt_vars)
    extra = sorted(tgt_vars - src_vars)
    if missing or extra:
        parts = []
        if missing:
            parts.append(f"missing={missing}")
        if extra:
            parts.append(f"extra={extra}")
        return QACheckResult(
            check_name="placeholder_parity",
            passed=False,
            severity="blocker",
            detail=f"Placeholder mismatch ({', '.join(parts)})",
        )
    return QACheckResult(
        check_name="placeholder_parity",
        passed=True,
        severity="info",
        detail=f"All {len(src_vars)} placeholders preserved",
    )


def _check_length_expansion(
    source_text: str,
    candidate_text: str,
    target_locale: str,
    max_length_ratio: float,
) -> QACheckResult:
    src_len = max(len(source_text.strip()), 1)
    tgt_len = len(candidate_text.strip())
    locale_mult = LOCALE_EXPANSION_MULTIPLIERS.get(target_locale, 1.0)
    # Short UI labels naturally expand further in Romance/Germanic translations.
    allowed_chars = max(int(round(src_len * max_length_ratio * locale_mult)), src_len + 14)
    if tgt_len > allowed_chars:
        severity = "blocker" if tgt_len > int(allowed_chars * 1.25) else "warning"
        return QACheckResult(
            check_name="length_expansion_bounds",
            passed=False,
            severity=severity,
            detail=f"Expanded length {tgt_len} exceeds bound {allowed_chars} (source={src_len})",
        )
    return QACheckResult(
        check_name="length_expansion_bounds",
        passed=True,
        severity="info",
        detail=f"Length {tgt_len} within bound {allowed_chars}",
    )


def _check_rtl_isolate_safety(
    candidate_text: str,
    target_locale: str,
    is_rtl: bool,
) -> QACheckResult:
    if not is_rtl:
        return QACheckResult(
            check_name="rtl_unicode_isolate_safety",
            passed=True,
            severity="info",
            detail=f"LTR locale ({target_locale}) does not require RTL isolates",
        )

    for ctrl in LEGACY_BIDI_CONTROLS:
        if ctrl in candidate_text:
            return QACheckResult(
                check_name="rtl_unicode_isolate_safety",
                passed=False,
                severity="blocker",
                detail="Legacy directional override character detected; use Unicode LRI/PDI isolates",
            )

    open_isolates = candidate_text.count(LRI) + candidate_text.count(FSI)
    close_isolates = candidate_text.count(PDI)
    if open_isolates != close_isolates:
        return QACheckResult(
            check_name="rtl_unicode_isolate_safety",
            passed=False,
            severity="blocker",
            detail=f"Unbalanced Unicode bidi isolates (open={open_isolates}, close={close_isolates})",
        )

    # Strip placeholders and check if non-isolated ASCII alphanumeric tokens (e.g., SKUs, codes, currencies)
    # appear outside LRI..PDI spans.
    without_isolated = re.sub(r"[\u2066\u2068][^\u2069]*\u2069", "", candidate_text)
    without_placeholders = PLACEHOLDER_RE.sub("", without_isolated)
    bare_latin_or_digits = re.findall(r"[A-Za-z0-9]{2,}", without_placeholders)
    if bare_latin_or_digits:
        return QACheckResult(
            check_name="rtl_unicode_isolate_safety",
            passed=False,
            severity="blocker",
            detail=f"Unisolated LTR token(s) in RTL text: {bare_latin_or_digits}",
        )

    return QACheckResult(
        check_name="rtl_unicode_isolate_safety",
        passed=True,
        severity="info",
        detail=f"Balanced RTL isolates (count={open_isolates})",
    )


def _check_glossary_consistency(
    source_text: str,
    candidate_text: str,
    glossary_rules: list[dict[str, Any]],
) -> QACheckResult:
    # Strip ICU placeholders before matching natural-language glossary terms.
    clean_source = PLACEHOLDER_RE.sub(" ", source_text)
    clean_target = PLACEHOLDER_RE.sub(" ", candidate_text)
    violations: list[str] = []
    for rule in glossary_rules:
        src_term = str(rule["source_term"])
        case_sensitive = bool(rule.get("case_sensitive", False))
        haystack = clean_source if case_sensitive else clean_source.lower()
        needle = src_term if case_sensitive else src_term.lower()
        if not re.search(rf"\b{re.escape(needle)}\b", haystack):
            continue

        preferred = str(rule["preferred_translation"])
        forbidden = rule.get("forbidden_pattern")
        tgt_hay = clean_target if case_sensitive else clean_target.lower()
        pref_needle = preferred if case_sensitive else preferred.lower()
        if pref_needle not in tgt_hay:
            violations.append(f"missing '{preferred}' for '{src_term}'")
        if forbidden:
            forb_needle = str(forbidden) if case_sensitive else str(forbidden).lower()
            if forb_needle in tgt_hay:
                violations.append(f"forbidden term '{forbidden}' found")

    if violations:
        return QACheckResult(
            check_name="glossary_consistency",
            passed=False,
            severity="blocker",
            detail="; ".join(violations),
        )
    return QACheckResult(
        check_name="glossary_consistency",
        passed=True,
        severity="info",
        detail="Glossary terminology consistent",
    )


def evaluate_candidate_qa(
    source_text: str,
    candidate_text: str,
    target_locale: str,
    is_rtl: bool,
    mt_confidence: float,
    max_length_ratio: float = 1.5,
    glossary_rules: list[dict[str, Any]] | None = None,
) -> QAEvaluation:
    """Run all pre-publish QA checks for a translation candidate and compute HITL routing."""
    checks = [
        _check_placeholder_parity(source_text, candidate_text),
        _check_length_expansion(source_text, candidate_text, target_locale, max_length_ratio),
        _check_rtl_isolate_safety(candidate_text, target_locale, is_rtl),
        _check_glossary_consistency(source_text, candidate_text, glossary_rules or []),
    ]

    flags = [c.check_name for c in checks if not c.passed]
    has_blocker = any((not c.passed) and c.severity == "blocker" for c in checks)
    has_warning = any((not c.passed) and c.severity == "warning" for c in checks)

    pass_ratio = sum(1 for c in checks if c.passed) / len(checks)
    penalty = 0.0
    for chk in checks:
        if not chk.passed:
            penalty += 0.35 if chk.severity == "blocker" else 0.12

    qa_score = round(max(0.0, min(1.0, (0.55 * mt_confidence + 0.45 * pass_ratio) - penalty)), 4)
    qa_passed = (not has_blocker) and qa_score >= 0.80

    if has_blocker:
        recommended_status = "needs_edit"
    elif (not qa_passed) or has_warning or mt_confidence < 0.88:
        recommended_status = "pending_review"
    else:
        recommended_status = "approved"

    return QAEvaluation(
        qa_score=qa_score,
        qa_passed=qa_passed,
        flags=flags,
        checks=checks,
        recommended_status=recommended_status,
    )


def evaluate_plural_coverage(
    catalog: CLDRCatalog,
    target_locale: str,
    supplied_categories: set[str],
) -> QACheckResult:
    """Verify a pluralized string provides all CLDR cardinal categories for target_locale."""
    required = set(catalog.get_plural_categories(target_locale, "cardinal"))
    missing = sorted(required - supplied_categories)
    if missing:
        return QACheckResult(
            check_name="cldr_plural_coverage",
            passed=False,
            severity="blocker",
            detail=f"Missing CLDR plural categories for {target_locale}: {missing}",
        )
    return QACheckResult(
        check_name="cldr_plural_coverage",
        passed=True,
        severity="info",
        detail=f"All {len(required)} CLDR plural categories supplied for {target_locale}",
    )
