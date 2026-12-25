import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from cli.i18n_extract import scan_directory
from i18n_sdk.cldr_loader import TARGET_LOCALES, load_cldr_catalog
from i18n_sdk.formatter import LocaleEngine
from pipeline.qa_gates import evaluate_candidate_qa, evaluate_plural_coverage
from pipeline.store import LocalizationStore
from run_pipeline import run_pipeline


class TestPolyglotLocalizationPlatform(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = load_cldr_catalog("data/raw")
        cls.engine = LocaleEngine(cls.catalog)

    def test_cldr_catalog_sha256_and_plural_rules(self) -> None:
        self.assertGreaterEqual(len(self.catalog.datasets), 9)
        for ds in self.catalog.datasets:
            self.assertEqual(len(ds.sha256), 64)
            self.assertGreater(ds.rows, 0)

        # Cardinal plural checks directly against CLDR plurals.json
        self.assertEqual(self.engine.resolve_plural("en", 1), "one")
        self.assertEqual(self.engine.resolve_plural("en", 2), "other")
        self.assertEqual(self.engine.resolve_plural("ar", 0), "zero")
        self.assertEqual(self.engine.resolve_plural("ar", 1), "one")
        self.assertEqual(self.engine.resolve_plural("ar", 2), "two")
        self.assertEqual(self.engine.resolve_plural("ar", 5), "few")
        self.assertEqual(self.engine.resolve_plural("ar", 11), "many")
        self.assertEqual(self.engine.resolve_plural("ar", 100), "other")
        self.assertEqual(self.engine.resolve_plural("ru", 21), "one")
        self.assertEqual(self.engine.resolve_plural("ru", 23), "few")
        self.assertEqual(self.engine.resolve_plural("ru", 25), "many")
        self.assertEqual(self.engine.resolve_plural("ja", 5), "other")

        # Ordinal plural checks directly against CLDR ordinals.json
        self.assertEqual(self.engine.resolve_plural("en", 1, rule_type="ordinal"), "one")
        self.assertEqual(self.engine.resolve_plural("en", 2, rule_type="ordinal"), "two")
        self.assertEqual(self.engine.resolve_plural("en", 3, rule_type="ordinal"), "few")
        self.assertEqual(self.engine.resolve_plural("en", 4, rule_type="ordinal"), "other")

    def test_locale_formatting_currency_precision_and_rtl(self) -> None:
        for rtl_loc in ("ar", "he", "fa", "ur"):
            self.assertEqual(self.engine.get_direction(rtl_loc), "rtl")
        for ltr_loc in ("en", "es", "fr", "de", "ja", "hi", "zh-Hans", "pt-BR", "ko", "ru"):
            self.assertEqual(self.engine.get_direction(ltr_loc), "ltr")

        self.assertEqual(self.engine.format_number("de", 12345.67, decimals=2), "12.345,67")
        self.assertEqual(self.engine.format_currency("ja", 1250, "JPY"), "¥1,250")
        self.assertEqual(self.engine.format_currency("en", 1250.5, "USD"), "$1,250.50")

        kwd_ar = self.engine.format_currency("ar", 12.5, "KWD")
        self.assertTrue(kwd_ar.startswith("\u2066") and kwd_ar.endswith("\u2069"))
        self.assertIn("12.500", kwd_ar)

        self.assertEqual(self.engine.format_date("ja", "2026-08-15"), "2026年8月15日")
        self.assertEqual(self.engine.format_date("en", "2026-08-15"), "Aug 15, 2026")

    def test_qa_gates_catch_all_defect_classes(self) -> None:
        # 1. Placeholder parity failure
        ph_fail = evaluate_candidate_qa(
            source_text="Total due: {amount} ({currency})",
            candidate_text="Total dû : {amount}",
            target_locale="fr",
            is_rtl=False,
            mt_confidence=0.95,
        )
        self.assertFalse(ph_fail.qa_passed)
        self.assertIn("placeholder_parity", ph_fail.flags)
        self.assertEqual(ph_fail.recommended_status, "needs_edit")

        # 2. Unisolated LTR brand token in RTL text
        rtl_fail = evaluate_candidate_qa(
            source_text="Welcome {name}",
            candidate_text="مرحبا PolyglotDesk {name}",
            target_locale="ar",
            is_rtl=True,
            mt_confidence=0.95,
        )
        self.assertFalse(rtl_fail.qa_passed)
        self.assertIn("rtl_unicode_isolate_safety", rtl_fail.flags)

        # 3. Properly isolated RTL token passes
        rtl_pass = evaluate_candidate_qa(
            source_text="Welcome {name}",
            candidate_text="مرحبا \u2066PolyglotDesk\u2069 {name}",
            target_locale="ar",
            is_rtl=True,
            mt_confidence=0.95,
        )
        self.assertTrue(rtl_pass.qa_passed)

        # 4. Glossary consistency check ignores {placeholder} variable names, catches prose violations
        glossary = [{"source_term": "workspace", "preferred_translation": "espace de travail", "forbidden_pattern": "atelier"}]
        gl_pass = evaluate_candidate_qa(
            source_text="Total for {workspace}",
            candidate_text="Total pour {workspace}",
            target_locale="fr",
            is_rtl=False,
            mt_confidence=0.95,
            glossary_rules=glossary,
        )
        self.assertTrue(gl_pass.qa_passed)

        gl_fail = evaluate_candidate_qa(
            source_text="Workspace settings",
            candidate_text="Paramètres de l'atelier",
            target_locale="fr",
            is_rtl=False,
            mt_confidence=0.95,
            glossary_rules=glossary,
        )
        self.assertFalse(gl_fail.qa_passed)
        self.assertIn("glossary_consistency", gl_fail.flags)

        # 5. CLDR plural coverage
        cov_fail = evaluate_plural_coverage(self.catalog, "ar", {"one", "other"})
        self.assertFalse(cov_fail.passed)
        cov_pass = evaluate_plural_coverage(self.catalog, "ar", {"zero", "one", "two", "few", "many", "other"})
        self.assertTrue(cov_pass.passed)

    def test_cli_static_extractor(self) -> None:
        web_report = scan_directory("web/src")
        self.assertGreaterEqual(web_report.scanned_files, 3)
        self.assertGreaterEqual(len(web_report.extracted_keys), 10)
        self.assertEqual(len(web_report.hardcoded_findings), 0)

        with tempfile.TemporaryDirectory() as tmp:
            sample_tsx = Path(tmp) / "SampleWidget.tsx"
            sample_tsx.write_text(
                'export function SampleWidget({ t }: any) {\n'
                '  return (\n'
                '    <div>\n'
                '      <h1>Hardcoded Banner Title</h1>\n'
                '      <input placeholder="Enter email address" />\n'
                '      <span>{t("valid.key")}</span>\n'
                '      <span>{t("missing.catalog.key")}</span>\n'
                '    </div>\n'
                '  );\n'
                '}\n',
                encoding="utf-8",
            )
            rep = scan_directory(tmp, registered_keys={"valid.key"})
            self.assertEqual(rep.missing_keys, ["missing.catalog.key"])
            self.assertEqual(len(rep.hardcoded_findings), 2)

    def test_end_to_end_pipeline_and_bundle_checksums(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db_path = tmp_path / "test_store.db"
            bundle_dir = tmp_path / "bundles"
            summary_path = tmp_path / "validation_summary.json"

            summary = run_pipeline(
                raw_dir="data/raw",
                db_path=db_path,
                bundle_dir=bundle_dir,
                summary_path=summary_path,
            )

            self.assertTrue(summary_path.exists())
            self.assertEqual(summary["supported_locales_count"], len(TARGET_LOCALES))
            self.assertEqual(summary["qa_pipeline"]["qa_gate_recall"], 1.0)
            self.assertEqual(summary["qa_pipeline"]["qa_gate_precision"], 1.0)
            self.assertGreaterEqual(summary["published_bundles"]["bundle_count"], 14)

            manifest_file = bundle_dir / "v1.0.0" / "bundle_manifest.json"
            self.assertTrue(manifest_file.exists())
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            for entry in manifest:
                bundle_bytes = Path(entry["local_path"]).read_bytes()
                self.assertEqual(hashlib.sha256(bundle_bytes).hexdigest(), entry["sha256"])

            # Verify SQLite readiness view directly
            store = LocalizationStore(db_path=db_path, schema_path="sql/schema.sql")
            try:
                readiness = store.get_readiness_summary()
                self.assertEqual(len(readiness), len(TARGET_LOCALES))
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
