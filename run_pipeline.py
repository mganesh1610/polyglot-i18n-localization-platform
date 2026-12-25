#!/usr/bin/env python3
"""End-to-end Polyglot i18n & Localization Platform pipeline runner."""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any

from cli.i18n_extract import scan_directory
from i18n_sdk.cldr_loader import CLDRCatalog, TARGET_LOCALES, load_cldr_catalog
from i18n_sdk.formatter import LocaleEngine, wrap_ltr_isolate
from pipeline.store import LocalizationStore


SOURCE_STRING_CATALOG: list[dict[str, Any]] = [
    {
        "string_key": "checkout.summary.total",
        "source_text": "Total due for {workspace}: {amount} ({currency})",
        "plural_enabled": False,
        "domain": "billing",
        "max_length_ratio": 1.65,
        "component_path": "web/src/components/LocalePreviewCard.tsx",
        "experiment_key": "exp_checkout_copy_v2",
    },
    {
        "string_key": "workspace.items.remaining",
        "source_text": "{count} items remaining in {workspace}",
        "plural_enabled": True,
        "domain": "workspace",
        "max_length_ratio": 1.75,
        "component_path": "web/src/components/LocalePreviewCard.tsx",
        "experiment_key": "exp_checkout_copy_v2",
    },
    {
        "string_key": "workspace.header.title",
        "source_text": "Workspace Settings",
        "plural_enabled": False,
        "domain": "workspace",
        "max_length_ratio": 1.85,
        "component_path": "web/src/components/LocalePreviewCard.tsx",
        "experiment_key": "exp_checkout_copy_v2",
    },
    {
        "string_key": "review.queue.title",
        "source_text": "Linguist Review Queue",
        "plural_enabled": False,
        "domain": "workbench",
        "max_length_ratio": 1.60,
        "component_path": "web/src/components/LinguistReviewQueue.tsx",
        "experiment_key": None,
    },
    {
        "string_key": "review.queue.aria_label",
        "source_text": "Linguist translation review queue",
        "plural_enabled": False,
        "domain": "workbench",
        "max_length_ratio": 1.65,
        "component_path": "web/src/components/LinguistReviewQueue.tsx",
        "experiment_key": None,
    },
    {
        "string_key": "review.action.approve",
        "source_text": "Approve",
        "plural_enabled": False,
        "domain": "workbench",
        "max_length_ratio": 1.60,
        "component_path": "web/src/components/LinguistReviewQueue.tsx",
        "experiment_key": None,
    },
    {
        "string_key": "review.action.needs_edit",
        "source_text": "Request Edit",
        "plural_enabled": False,
        "domain": "workbench",
        "max_length_ratio": 1.65,
        "component_path": "web/src/components/LinguistReviewQueue.tsx",
        "experiment_key": None,
    },
    {
        "string_key": "review.diff.source",
        "source_text": "Source (en)",
        "plural_enabled": False,
        "domain": "workbench",
        "max_length_ratio": 1.60,
        "component_path": "web/src/components/LinguistReviewQueue.tsx",
        "experiment_key": None,
    },
    {
        "string_key": "review.diff.target",
        "source_text": "Localized Target",
        "plural_enabled": False,
        "domain": "workbench",
        "max_length_ratio": 1.65,
        "component_path": "web/src/components/LinguistReviewQueue.tsx",
        "experiment_key": None,
    },
    {
        "string_key": "review.score.badge",
        "source_text": "QA {score}%",
        "plural_enabled": False,
        "domain": "workbench",
        "max_length_ratio": 1.60,
        "component_path": "web/src/components/LinguistReviewQueue.tsx",
        "experiment_key": None,
    },
    {
        "string_key": "preview.card.title",
        "source_text": "Locale Preview ({locale})",
        "plural_enabled": False,
        "domain": "workbench",
        "max_length_ratio": 1.65,
        "component_path": "web/src/components/LocalePreviewCard.tsx",
        "experiment_key": None,
    },
    {
        "string_key": "preview.toggle.direction",
        "source_text": "Direction: {dir}",
        "plural_enabled": False,
        "domain": "workbench",
        "max_length_ratio": 1.65,
        "component_path": "web/src/components/LocalePreviewCard.tsx",
        "experiment_key": None,
    },
    {
        "string_key": "experiment.panel.title",
        "source_text": "Localization Readiness: {experimentKey}",
        "plural_enabled": False,
        "domain": "experiments",
        "max_length_ratio": 1.65,
        "component_path": "web/src/components/ExperimentReadinessPanel.tsx",
        "experiment_key": "exp_checkout_copy_v2",
    },
    {
        "string_key": "experiment.panel.ready_count",
        "source_text": "{ready} of {total} locales ready",
        "plural_enabled": False,
        "domain": "experiments",
        "max_length_ratio": 1.70,
        "component_path": "web/src/components/ExperimentReadinessPanel.tsx",
        "experiment_key": "exp_checkout_copy_v2",
    },
]

# Base localized templates per locale for core keys (with RTL isolate protection on embedded LTR tokens)
CHECKOUT_TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        "checkout.summary.total": "Total due for {workspace}: {amount} ({currency})",
        "review.queue.title": "Linguist Review Queue",
        "review.action.approve": "Approve",
        "review.action.needs_edit": "Request Edit",
    },
    "es": {
        "checkout.summary.total": "Total a pagar en {workspace}: {amount} ({currency})",
        "review.queue.title": "Cola de revisión lingüística",
        "review.action.approve": "Aprobar",
        "review.action.needs_edit": "Solicitar edición",
    },
    "fr": {
        "checkout.summary.total": "Total dû pour {workspace} : {amount} ({currency})",
        "review.queue.title": "File de révision linguistique",
        "review.action.approve": "Approuver",
        "review.action.needs_edit": "Demander une modification",
    },
    "de": {
        "checkout.summary.total": "Gesamtbetrag für {workspace}: {amount} ({currency})",
        "review.queue.title": "Linguistische Prüfwarteschlange",
        "review.action.approve": "Freigeben",
        "review.action.needs_edit": "Änderung anfordern",
    },
    "ja": {
        "checkout.summary.total": "{workspace} のお支払い合計: {amount} ({currency})",
        "review.queue.title": "リンギスト確認キュー",
        "review.action.approve": "承認",
        "review.action.needs_edit": "修正を依頼",
    },
    "hi": {
        "checkout.summary.total": "{workspace} के लिए कुल देय: {amount} ({currency})",
        "review.queue.title": "भाषाविद् समीक्षा कतार",
        "review.action.approve": "स्वीकृत करें",
        "review.action.needs_edit": "संपादन अनुरोध",
    },
    "zh-Hans": {
        "checkout.summary.total": "{workspace} 应付总额：{amount}（{currency}）",
        "review.queue.title": "语言专家审核队列",
        "review.action.approve": "批准",
        "review.action.needs_edit": "请求修改",
    },
    "pt-BR": {
        "checkout.summary.total": "Total devido para {workspace}: {amount} ({currency})",
        "review.queue.title": "Fila de revisão linguística",
        "review.action.approve": "Aprovar",
        "review.action.needs_edit": "Solicitar edição",
    },
    "ko": {
        "checkout.summary.total": "{workspace} 결제 총액: {amount} ({currency})",
        "review.queue.title": "언어 검수 대기열",
        "review.action.approve": "승인",
        "review.action.needs_edit": "수정 요청",
    },
    "ru": {
        "checkout.summary.total": "Итого к оплате для {workspace}: {amount} ({currency})",
        "review.queue.title": "Очередь лингвистической проверки",
        "review.action.approve": "Одобрить",
        "review.action.needs_edit": "Запросить правку",
    },
    "ar": {
        "checkout.summary.total": "الإجمالي المستحق لـ {workspace}: {amount} ({currency})",
        "review.queue.title": "قائمة انتظار المراجعة اللغوية",
        "review.action.approve": "اعتماد",
        "review.action.needs_edit": "طلب تعديل",
    },
    "he": {
        "checkout.summary.total": "הסכום לתשלום עבור {workspace}: {amount} ({currency})",
        "review.queue.title": "תור סקירה לשונית",
        "review.action.approve": "אישור",
        "review.action.needs_edit": "בקשת עריכה",
    },
    "fa": {
        "checkout.summary.total": "مبلغ قابل پرداخت برای {workspace}: {amount} ({currency})",
        "review.queue.title": "صف بازبینی زبان‌شناسی",
        "review.action.approve": "تأیید",
        "review.action.needs_edit": "درخواست ویرایش",
    },
    "ur": {
        "checkout.summary.total": "{workspace} کے لیے کل واجب الادا رقم: {amount} ({currency})",
        "review.queue.title": "لسانی جائزہ قطار",
        "review.action.approve": "منظور کریں",
        "review.action.needs_edit": "ترمیم کی درخواست کریں",
    },
}

PLURAL_MESSAGES_BY_LOCALE: dict[str, dict[str, str]] = {
    "en": {
        "one": "{count} workspace item remaining in {workspace}",
        "other": "{count} workspace items remaining in {workspace}",
    },
    "es": {
        "one": "Queda {count} elemento en {workspace}",
        "many": "Quedan {count} elementos en {workspace}",
        "other": "Quedan {count} elementos en {workspace}",
    },
    "fr": {
        "one": "{count} élément restant dans {workspace}",
        "many": "{count} éléments restants dans {workspace}",
        "other": "{count} éléments restants dans {workspace}",
    },
    "de": {
        "one": "Noch {count} Element in {workspace}",
        "other": "Noch {count} Elemente in {workspace}",
    },
    "ja": {
        "other": "{workspace} に残り {count} 件の項目",
    },
    "hi": {
        "one": "{workspace} में {count} आइटम शेष",
        "other": "{workspace} में {count} आइटम शेष",
    },
    "zh-Hans": {
        "other": "{workspace} 中剩余 {count} 个项目",
    },
    "pt-BR": {
        "one": "{count} item restante em {workspace}",
        "many": "{count} itens restantes em {workspace}",
        "other": "{count} itens restantes em {workspace}",
    },
    "ko": {
        "other": "{workspace}에 남은 항목 {count}개",
    },
    "ru": {
        "one": "В {workspace} остался {count} элемент",
        "few": "В {workspace} осталось {count} элемента",
        "many": "В {workspace} осталось {count} элементов",
        "other": "В {workspace} осталось {count} элементов",
    },
    "ar": {
        "zero": "لا توجد عناصر متبقية في {workspace} ({count})",
        "one": "عنصر واحد متبقٍ في {workspace} ({count})",
        "two": "عنصران متبقيان في {workspace} ({count})",
        "few": "{count} عناصر متبقية في {workspace}",
        "many": "{count} عنصرًا متبقيًا في {workspace}",
        "other": "{count} عنصر متبقٍ في {workspace}",
    },
    "he": {
        "one": "פריט {count} נותר ב-{workspace}",
        "two": "{count} פריטים נותרו ב-{workspace}",
        "other": "{count} פריטים נותרו ב-{workspace}",
    },
    "fa": {
        "one": "{count} مورد در {workspace} باقی مانده است",
        "other": "{count} مورد در {workspace} باقی مانده است",
    },
    "ur": {
        "one": "{workspace} میں {count} آئٹم باقی ہے",
        "other": "{workspace} میں {count} آئٹمز باقی ہیں",
    },
}


def run_cldr_rule_sweep(catalog: CLDRCatalog) -> dict[str, Any]:
    """Evaluate real Unicode CLDR cardinal/ordinal rules across all CLDR locales."""
    sample_values = [0, 1, 2, 3, 5, 11, 21, 22, 25, 100]
    cardinal_evals = 0
    ordinal_evals = 0

    for locale in catalog.cardinal_rules:
        for val in sample_values:
            catalog.resolve_plural(locale, val, rule_type="cardinal")
            cardinal_evals += 1

    for locale in catalog.ordinal_rules:
        for val in sample_values:
            catalog.resolve_plural(locale, val, rule_type="ordinal")
            ordinal_evals += 1

    currency_checks = 0
    for code in catalog.currency_fractions:
        catalog.get_currency_digits(code)
        currency_checks += 1

    return {
        "cardinal_locales_tested": len(catalog.cardinal_rules),
        "ordinal_locales_tested": len(catalog.ordinal_rules),
        "cardinal_evaluations": cardinal_evals,
        "ordinal_evaluations": ordinal_evals,
        "currency_fraction_rules_checked": currency_checks,
        "total_cldr_evaluations": cardinal_evals + ordinal_evals + currency_checks,
    }


def run_pipeline(
    raw_dir: str | Path = "data/raw",
    db_path: str | Path = "data/localization_platform.db",
    bundle_dir: str | Path = "outputs/object_storage_bundles",
    summary_path: str | Path = "outputs/validation_summary.json",
) -> dict[str, Any]:
    started = time.perf_counter()

    catalog = load_cldr_catalog(raw_dir=raw_dir)
    engine = LocaleEngine(catalog)
    cldr_sweep = run_cldr_rule_sweep(catalog)

    # Scan React/TSX components with CLI extractor
    extraction = scan_directory("web/src")

    store = LocalizationStore(db_path=db_path, schema_path="sql/schema.sql")
    try:
        store.init_schema()
        seeded_locales = store.seed_locales(engine)

        # Seed glossary rules
        glossary_defs = [
            ("workspace", "fr", "espace de travail", "atelier"),
            ("workspace", "de", "Arbeitsbereich", "Werkstatt"),
            ("workspace", "es", "espacio de trabajo", "taller"),
            ("Approve", "de", "Freigeben", "Akzeptieren"),
        ]
        for src_term, loc, pref, forb in glossary_defs:
            store.upsert_glossary_term(src_term, loc, pref, forbidden_pattern=forb)

        # Seed catalog strings
        for item in SOURCE_STRING_CATALOG:
            store.upsert_source_string(**item)

        # Track labeled defect benchmarks to compute true QA detection precision/recall
        seeded_defect_labels: dict[int, bool] = {}

        # 1) Seed clean control translations across all 14 locales
        for loc in TARGET_LOCALES:
            loc_map = CHECKOUT_TRANSLATIONS[loc]
            for s_key, text in loc_map.items():
                cid = store.upsert_candidate(
                    string_key=s_key,
                    target_locale=loc,
                    candidate_text=text,
                    mt_confidence=0.95,
                    variant_flag="control",
                    plural_category="other",
                )
                seeded_defect_labels[cid] = False

            # Plural entries for workspace.items.remaining
            plural_map = PLURAL_MESSAGES_BY_LOCALE[loc]
            for cat, p_text in plural_map.items():
                cid = store.upsert_candidate(
                    string_key="workspace.items.remaining",
                    target_locale=loc,
                    candidate_text=p_text,
                    mt_confidence=0.94,
                    variant_flag="control",
                    plural_category=cat,
                )
                seeded_defect_labels[cid] = False

        # 2) Seed A/B experiment variant_b copy + deliberate realistic defects for QA benchmarking
        variant_b_clean = {
            "en": "Amount payable for {workspace}: {amount} ({currency})",
            "es": "Importe a pagar en {workspace}: {amount} ({currency})",
            "ja": "{workspace} の請求額: {amount} ({currency})",
            "ar": f"المبلغ المستحق لـ {wrap_ltr_isolate('Polyglot')} {{workspace}}: {{amount}} ({{currency}})",
            "he": f"סכום לתשלום עבור {wrap_ltr_isolate('Polyglot')} {{workspace}}: {{amount}} ({{currency}})",
        }
        for loc, text in variant_b_clean.items():
            cid = store.upsert_candidate(
                string_key="checkout.summary.total",
                target_locale=loc,
                candidate_text=text,
                mt_confidence=0.92,
                variant_flag="variant_b",
                plural_category="other",
            )
            seeded_defect_labels[cid] = False

        # Deliberate defects on variant_b / experiment audit candidates
        defect_cases = [
            # Missing {currency} placeholder in French variant_b
            ("checkout.summary.total", "fr", "Montant dû pour {workspace} : {amount}", 0.91, "variant_b", "other"),
            # Unisolated ASCII brand token in Arabic RTL copy
            ("checkout.summary.total", "ar", "المبلغ المستحق لـ PolyglotDesk {workspace}: {amount} ({currency})", 0.90, "variant_c_qa_test", "other"),
            # Length expansion overflow in German button label
            ("review.action.approve", "de", "Diese Lokalisierungsänderung jetzt endgültig freigeben und veröffentlichen", 0.89, "variant_b", "other"),
            # Forbidden glossary literalism in French ("atelier" instead of "espace de travail")
            ("workspace.header.title", "fr", "Paramètres de l'atelier", 0.86, "variant_b", "other"),
            # Low MT confidence string routed to HITL pending_review (clean text, low confidence)
            ("checkout.summary.total", "ko", "{workspace} 청구 총액: {amount} ({currency})", 0.79, "variant_b", "other"),
        ]

        # Seed a clean French control string for workspace.header.title
        cid_clean_fr = store.upsert_candidate(
            string_key="workspace.header.title",
            target_locale="fr",
            candidate_text="Paramètres de l'espace de travail",
            mt_confidence=0.95,
            variant_flag="control",
            plural_category="other",
        )
        seeded_defect_labels[cid_clean_fr] = False

        # Seed a clean glossary-checked French workspace variant_b test and a missing-plural Russian variant_b test
        for s_key, loc, text, conf, v_flag, p_cat in defect_cases:
            cid = store.upsert_candidate(
                string_key=s_key,
                target_locale=loc,
                candidate_text=text,
                mt_confidence=conf,
                variant_flag=v_flag,
                plural_category=p_cat,
            )
            seeded_defect_labels[cid] = v_flag != "variant_b" or loc != "ko"

        # Seed Russian variant_b missing 'many' plural form
        for cat in ("one", "few"):
            cid = store.upsert_candidate(
                string_key="workspace.items.remaining",
                target_locale="ru",
                candidate_text=PLURAL_MESSAGES_BY_LOCALE["ru"][cat],
                mt_confidence=0.93,
                variant_flag="variant_b",
                plural_category=cat,
            )
            seeded_defect_labels[cid] = True

        qa_summary = store.run_all_qa_gates(catalog)

        # Evaluate QA defect detection metrics
        eval_rows = store.conn.execute(
            "SELECT candidate_id, qa_passed, review_status FROM translation_candidates"
        ).fetchall()
        tp = fp = tn = fn = 0
        for row in eval_rows:
            cid = int(row["candidate_id"])
            actual_defect = seeded_defect_labels.get(cid, False)
            predicted_flagged = (not bool(row["qa_passed"])) or row["review_status"] == "needs_edit"
            if actual_defect and predicted_flagged:
                tp += 1
            elif (not actual_defect) and predicted_flagged:
                fp += 1
            elif (not actual_defect) and (not predicted_flagged):
                tn += 1
            else:
                fn += 1

        precision = round(tp / max(tp + fp, 1), 4)
        recall = round(tp / max(tp + fn, 1), 4)

        # Simulate HITL linguist remediation for the low-confidence Korean string
        queue_before_hitl = store.get_review_queue()
        for item in queue_before_hitl:
            if item["target_locale"] == "ko" and item["variant_flag"] == "variant_b":
                store.apply_linguist_review(
                    candidate_id=int(item["candidate_id"]),
                    new_status="approved",
                    reviewer_id="linguist_ko_01",
                )

        # Export versioned JSON locale bundles for approved strings
        manifests = store.export_approved_bundles(output_root=bundle_dir, version_tag="v1.0.0")
        readiness = store.get_readiness_summary()
        queue_after_hitl = store.get_review_queue()
    finally:
        store.close()

    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

    summary = {
        "platform": "polyglot-i18n-localization-platform",
        "cldr_version": catalog.version,
        "unicode_version": catalog.unicode_version,
        "datasets": [
            {
                "key": ds.key,
                "name": ds.name,
                "url": ds.url,
                "sha256": ds.sha256,
                "bytes": ds.bytes_size,
                "rows": ds.rows,
            }
            for ds in catalog.datasets
        ],
        "cldr_catalog_counts": catalog.summary_counts(),
        "cldr_rule_sweep": cldr_sweep,
        "supported_locales_count": seeded_locales,
        "rtl_locales": [loc for loc in TARGET_LOCALES if engine.get_direction(loc) == "rtl"],
        "ltr_locales": [loc for loc in TARGET_LOCALES if engine.get_direction(loc) == "ltr"],
        "cli_extraction": {
            "scanned_tsx_ts_files": extraction.scanned_files,
            "extracted_ui_keys_count": len(extraction.extracted_keys),
            "hardcoded_findings_count": len(extraction.hardcoded_findings),
        },
        "qa_pipeline": {
            **qa_summary,
            "defect_detection_confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
            "qa_gate_precision": precision,
            "qa_gate_recall": recall,
            "hitl_queue_before_review": len(queue_before_hitl),
            "hitl_queue_after_review": len(queue_after_hitl),
        },
        "published_bundles": {
            "version_tag": "v1.0.0",
            "bundle_count": len(manifests),
            "variants": sorted({m["variant"] for m in manifests}),
            "locales_published": sorted({m["locale"] for m in manifests}),
        },
        "locale_readiness": readiness,
        "pipeline_runtime_ms": elapsed_ms,
    }

    out_path = Path(summary_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    result = run_pipeline()
    print(
        json.dumps(
            {
                "cldr_version": result["cldr_version"],
                "total_cldr_evaluations": result["cldr_rule_sweep"]["total_cldr_evaluations"],
                "candidates_evaluated": result["qa_pipeline"]["total_evaluated"],
                "qa_gate_precision": result["qa_pipeline"]["qa_gate_precision"],
                "qa_gate_recall": result["qa_pipeline"]["qa_gate_recall"],
                "bundles_published": result["published_bundles"]["bundle_count"],
                "runtime_ms": result["pipeline_runtime_ms"],
            },
            indent=2,
        )
    )
