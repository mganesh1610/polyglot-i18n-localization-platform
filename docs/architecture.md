# Polyglot i18n & Localization Platform Architecture

## Overview

`polyglot-i18n-localization-platform` implements an end-to-end internationalization (i18n) SDK, automated translation quality-assurance (QA) pipeline, Human-in-the-Loop (HITL) linguist review store, React/TypeScript preview workbench, static string extraction CLI, and Kubernetes deployment specification grounded in real Unicode CLDR data.

## End-to-End Pipeline Flow

```mermaid
flowchart LR
    CLDR["Unicode CLDR JSON\n(plurals, ordinals, currencyData,\nscriptMetadata, localenames)"] --> SDK["i18n_sdk\n(Python & TypeScript\nLocaleEngine)"]
    CLI["cli/i18n_extract.py\nStatic TSX/JS Extractor"] --> DB["SQLite / MySQL Store\n(sql/schema.sql)"]
    SDK --> QA["Pre-Publish QA Gates\n(Placeholder, Length, RTL,\nGlossary, Plural Parity)"]
    DB --> QA
    QA -->|Flagged / Low Confidence| HITL["HITL Linguist Review Queue\n(pending_review / needs_edit)"]
    QA -->|Approved| BUNDLE["Versioned JSON Bundles\n(outputs/object_storage_bundles)"]
    HITL -->|Linguist Approved| BUNDLE
    HITL --> UI["React + TypeScript Workbench\n(RTL Toggle, Side-by-Side Diff,\nExperiment Readiness)"]
    SDK --> UI
```

## Core Subsystems

1. **Unicode CLDR Ingestion & Validation (`i18n_sdk/cldr_loader.py`)**
   - Downloads and SHA-256 verifies official Unicode CLDR JSON payloads (`plurals.json`, `ordinals.json`, `currencyData.json`, `likelySubtags.json`, `scriptMetadata.json`, and `cldr-localenames-full`).
   - Compiles CLDR plural rule expressions (`n`, `i`, `v`, `w`, `f`, `t`, modulo `%`, ranges `..`, `and`/`or`) for cardinal and ordinal categories (`zero`, `one`, `two`, `few`, `many`, `other`).
   - Derives RTL/LTR directionality from CLDR `likelySubtags` + `scriptMetadata.rtl` (`Arab`, `Hebr` -> `rtl`).

2. **Shared Python & TypeScript Locale Engine (`i18n_sdk/formatter.py`, `i18n_sdk/ts/localeEngine.ts`)**
   - Locale-aware number, currency (honoring CLDR `_digits` precision, e.g. `JPY=0`, `USD=2`, `KWD=3`), and date formatting.
   - ICU message interpolation with automatic Unicode Bidirectional Isolate wrapping (`\u2066...\u2069`) for embedded LTR tokens inside RTL locales (`ar`, `he`, `fa`, `ur`).

3. **Automated Pre-Publish QA & HITL Review Store (`pipeline/qa_gates.py`, `pipeline/store.py`, `sql/schema.sql`)**
   - **Placeholder Parity**: Exact variable set matching (`{count}`, `{currency}`, `{name}`).
   - **Length Expansion Bounds**: Locale-adjusted visual expansion ratio checks to prevent UI truncation.
   - **RTL Unicode Isolate Safety**: Balanced isolate/bidi marker verification and protection of embedded Latin identifiers/numbers in RTL copy.
   - **Glossary Consistency**: Enforces preferred product terminology and blocks forbidden literal translations.
   - **CLDR Plural Category Coverage**: Ensures pluralized keys include every CLDR-required category for the target locale.

4. **Developer Extraction CLI (`cli/i18n_extract.py`)**
   - Scans `.tsx`, `.ts`, `.jsx`, `.js` source files for `t(...)` / `formatMessage(...)` key references, reports unregistered keys, and flags hardcoded JSX text nodes and UI attributes (`placeholder`, `aria-label`, `title`).

5. **React + TypeScript Review Workbench (`web/src/components/`)**
   - `LinguistReviewQueue.tsx`: Side-by-side diff, QA lint tags, A/B experiment variant badges, and review status transitions.
   - `LocalePreviewCard.tsx`: Interactive `dir="rtl"` / `dir="ltr"` toggle, plural category preview, and currency/date formatting sandbox.
   - `ExperimentReadinessPanel.tsx`: Per-locale QA pass-rate matrix and A/B bundle readiness tracker.
