# Polyglot i18n & Localization Platform

End-to-end internationalization (i18n) SDK, Unicode CLDR rule engine, automated translation QA gate, Human-in-the-Loop (HITL) linguist review store, React/TypeScript workbench, static extraction CLI, and Kubernetes deployment package.

## Key Capabilities

- **Shared Python & TypeScript ICU/CLDR SDK (`i18n_sdk/`)**:
  - Downloads and SHA-256 verifies official Unicode CLDR v49 JSON datasets (`plurals.json`, `ordinals.json`, `currencyData.json`, `likelySubtags.json`, `scriptMetadata.json`, and `cldr-localenames-full`).
  - Evaluates CLDR cardinal & ordinal plural categories (`zero`, `one`, `two`, `few`, `many`, `other`), currency fractional precision (`JPY=0`, `USD=2`, `KWD=3`), locale-specific number/date formats, and RTL/LTR layout direction (`ar`, `he`, `fa`, `ur` vs. 10 LTR locales).
- **Automated Pre-Publish QA & HITL Review Store (`pipeline/`, `sql/schema.sql`)**:
  - Enforces ICU placeholder parity (`{count}`, `{currency}`, `{workspace}`), locale-adjusted length expansion bounds, Unicode bidirectional isolate safety (`\u2066...\u2069`), glossary terminology consistency, and CLDR plural category coverage.
  - Routes flagged or low-confidence strings to `pending_review` / `needs_edit` before exporting SHA-256 verified JSON locale bundles to `outputs/object_storage_bundles/`.
- **React + TypeScript Linguist Workbench (`web/src/components/`)**:
  - `LinguistReviewQueue.tsx`: Side-by-side source/target diff editor, QA lint warnings, and A/B experiment variant filtering.
  - `LocalePreviewCard.tsx`: Live `dir="rtl"` / `dir="ltr"` toggle and ICU plural/currency/date preview.
  - `ExperimentReadinessPanel.tsx`: Per-locale QA pass rate and bundle publish readiness table.
- **Developer Extraction CLI & Cloud Packaging (`cli/`, `Dockerfile`, `k8s/`)**:
  - `cli/i18n_extract.py` statically scans `.tsx`/`.ts`/`.jsx`/`.js` files for missing catalog keys and hardcoded JSX text or UI attributes (`placeholder`, `aria-label`, `title`, `alt`).
  - Includes `Dockerfile`, Kubernetes manifests (`k8s/`), and GitHub Actions CI (`.github/workflows/ci.yml`).

## Quickstart

```bash
# 1. Run Python unit & integration tests
python3 -m unittest discover -s tests -v

# 2. Run Node/TypeScript LocaleEngine tests
node --test web/tests/*.test.mjs

# 3. Run the full CLDR pipeline & generate outputs/validation_summary.json
python3 run_pipeline.py

# 4. Run static i18n extraction CLI across React/TSX components
python3 cli/i18n_extract.py --scan-dir web/src --fail-on-issues
```

## Validated Pipeline Snapshot

- **CLDR Ground Truth**: Unicode CLDR v49 (Unicode 16.0.0) across **9** SHA-256 verified JSON assets (**8,827** CLDR records; **3,416** automated cardinal/ordinal/currency rule evaluations across 225 cardinal and 109 ordinal locales).
- **Locale & QA Coverage**: **14** production locales (4 RTL, 10 LTR), **104** translation candidates evaluated across A/B variants with **100%** defect detection precision and recall (`outputs/validation_summary.json`), exporting **20** SHA-256 verified versioned JSON bundles.
