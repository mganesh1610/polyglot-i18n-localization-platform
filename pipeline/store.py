"""SQLite execution store for localization QA, HITL linguist review, and bundle publishing."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any

from i18n_sdk.cldr_loader import CLDRCatalog
from i18n_sdk.formatter import LocaleEngine
from .qa_gates import evaluate_candidate_qa, evaluate_plural_coverage, extract_placeholders


class LocalizationStore:
    """Relational localization store backed by sql/schema.sql."""

    def __init__(self, db_path: str | Path, schema_path: str | Path = "sql/schema.sql") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.schema_path = Path(schema_path)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")

    def close(self) -> None:
        self.conn.close()

    def init_schema(self) -> None:
        sql_script = self.schema_path.read_text(encoding="utf-8")
        self.conn.executescript(sql_script)
        self.conn.commit()

    def seed_locales(self, engine: LocaleEngine) -> int:
        locales = engine.list_supported_locales()
        for loc in locales:
            self.conn.execute(
                """
                INSERT INTO locales (
                    locale_code, language_name, native_name, script_code,
                    direction, is_rtl, plural_categories_json, default_currency
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(locale_code) DO UPDATE SET
                    language_name = excluded.language_name,
                    native_name = excluded.native_name,
                    script_code = excluded.script_code,
                    direction = excluded.direction,
                    is_rtl = excluded.is_rtl,
                    plural_categories_json = excluded.plural_categories_json,
                    default_currency = excluded.default_currency
                """,
                (
                    loc["locale_code"],
                    loc["language_name"],
                    loc["native_name"],
                    loc["script_code"],
                    loc["direction"],
                    1 if loc["is_rtl"] else 0,
                    json.dumps(loc["plural_categories"]),
                    loc["default_currency"],
                ),
            )
        self.conn.commit()
        return len(locales)

    def upsert_glossary_term(
        self,
        source_term: str,
        target_locale: str,
        preferred_translation: str,
        forbidden_pattern: str | None = None,
        case_sensitive: bool = False,
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO glossary_terms (
                source_term, target_locale, preferred_translation, forbidden_pattern, case_sensitive
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(source_term, target_locale) DO UPDATE SET
                preferred_translation = excluded.preferred_translation,
                forbidden_pattern = excluded.forbidden_pattern,
                case_sensitive = excluded.case_sensitive
            """,
            (source_term, target_locale, preferred_translation, forbidden_pattern, 1 if case_sensitive else 0),
        )
        self.conn.commit()

    def upsert_source_string(
        self,
        string_key: str,
        source_text: str,
        plural_enabled: bool = False,
        domain: str = "core_ui",
        max_length_ratio: float = 1.5,
        component_path: str | None = None,
        experiment_key: str | None = None,
    ) -> int:
        placeholders = sorted(extract_placeholders(source_text))
        self.conn.execute(
            """
            INSERT INTO source_strings (
                string_key, source_locale, source_text, placeholders_json,
                plural_enabled, domain, max_length_ratio, component_path, experiment_key
            ) VALUES (?, 'en', ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(string_key) DO UPDATE SET
                source_text = excluded.source_text,
                placeholders_json = excluded.placeholders_json,
                plural_enabled = excluded.plural_enabled,
                domain = excluded.domain,
                max_length_ratio = excluded.max_length_ratio,
                component_path = excluded.component_path,
                experiment_key = excluded.experiment_key
            """,
            (
                string_key,
                source_text,
                json.dumps(placeholders),
                1 if plural_enabled else 0,
                domain,
                max_length_ratio,
                component_path,
                experiment_key,
            ),
        )
        self.conn.commit()
        row = self.conn.execute(
            "SELECT string_id FROM source_strings WHERE string_key = ?", (string_key,)
        ).fetchone()
        return int(row["string_id"])

    def upsert_candidate(
        self,
        string_key: str,
        target_locale: str,
        candidate_text: str,
        mt_confidence: float,
        variant_flag: str = "control",
        plural_category: str = "other",
    ) -> int:
        row = self.conn.execute(
            "SELECT string_id FROM source_strings WHERE string_key = ?", (string_key,)
        ).fetchone()
        if not row:
            raise KeyError(f"Unknown source string_key: {string_key}")
        string_id = int(row["string_id"])

        self.conn.execute(
            """
            INSERT INTO translation_candidates (
                string_id, target_locale, variant_flag, plural_category,
                candidate_text, mt_confidence, review_status
            ) VALUES (?, ?, ?, ?, ?, ?, 'pending_review')
            ON CONFLICT(string_id, target_locale, variant_flag, plural_category) DO UPDATE SET
                candidate_text = excluded.candidate_text,
                mt_confidence = excluded.mt_confidence
            """,
            (string_id, target_locale, variant_flag, plural_category, candidate_text, mt_confidence),
        )
        self.conn.commit()
        cand_row = self.conn.execute(
            """
            SELECT candidate_id FROM translation_candidates
            WHERE string_id = ? AND target_locale = ? AND variant_flag = ? AND plural_category = ?
            """,
            (string_id, target_locale, variant_flag, plural_category),
        ).fetchone()
        return int(cand_row["candidate_id"])

    def run_all_qa_gates(self, catalog: CLDRCatalog) -> dict[str, Any]:
        """Evaluate every candidate in the store and populate qa_audit_logs + review routing."""
        self.conn.execute("DELETE FROM qa_audit_logs")

        rows = self.conn.execute(
            """
            SELECT
                tc.candidate_id, tc.string_id, tc.target_locale, tc.variant_flag,
                tc.plural_category, tc.candidate_text, tc.mt_confidence,
                ss.string_key, ss.source_text, ss.plural_enabled, ss.max_length_ratio,
                l.is_rtl
            FROM translation_candidates tc
            JOIN source_strings ss ON ss.string_id = tc.string_id
            JOIN locales l ON l.locale_code = tc.target_locale
            ORDER BY tc.candidate_id
            """
        ).fetchall()

        glossary_by_locale: dict[str, list[dict[str, Any]]] = {}
        for g_row in self.conn.execute("SELECT * FROM glossary_terms").fetchall():
            glossary_by_locale.setdefault(g_row["target_locale"], []).append(dict(g_row))

        plural_groups: dict[tuple[int, str, str], list[int]] = {}
        plural_cats_supplied: dict[tuple[int, str, str], set[str]] = {}
        for r in rows:
            if r["plural_enabled"]:
                grp_key = (int(r["string_id"]), str(r["target_locale"]), str(r["variant_flag"]))
                plural_groups.setdefault(grp_key, []).append(int(r["candidate_id"]))
                plural_cats_supplied.setdefault(grp_key, set()).add(str(r["plural_category"]))

        plural_coverage_failures: dict[int, str] = {}
        for grp_key, cand_ids in plural_groups.items():
            _, target_locale, _ = grp_key
            cov_res = evaluate_plural_coverage(catalog, target_locale, plural_cats_supplied[grp_key])
            for cid in cand_ids:
                self.conn.execute(
                    """
                    INSERT INTO qa_audit_logs (candidate_id, check_name, passed, severity, detail)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (cid, cov_res.check_name, 1 if cov_res.passed else 0, cov_res.severity, cov_res.detail),
                )
                if not cov_res.passed:
                    plural_coverage_failures[cid] = cov_res.detail

        status_counts = {"approved": 0, "pending_review": 0, "needs_edit": 0}
        flag_counts: dict[str, int] = {}

        for r in rows:
            cid = int(r["candidate_id"])
            ev = evaluate_candidate_qa(
                source_text=str(r["source_text"]),
                candidate_text=str(r["candidate_text"]),
                target_locale=str(r["target_locale"]),
                is_rtl=bool(r["is_rtl"]),
                mt_confidence=float(r["mt_confidence"]),
                max_length_ratio=float(r["max_length_ratio"]),
                glossary_rules=glossary_by_locale.get(str(r["target_locale"]), []),
            )

            flags = list(ev.flags)
            qa_passed = ev.qa_passed
            qa_score = ev.qa_score
            recommended = ev.recommended_status

            if cid in plural_coverage_failures:
                flags.append("cldr_plural_coverage")
                qa_passed = False
                qa_score = round(max(0.0, qa_score - 0.25), 4)
                recommended = "needs_edit"

            for chk in ev.checks:
                self.conn.execute(
                    """
                    INSERT INTO qa_audit_logs (candidate_id, check_name, passed, severity, detail)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (cid, chk.check_name, 1 if chk.passed else 0, chk.severity, chk.detail),
                )

            for fl in flags:
                flag_counts[fl] = flag_counts.get(fl, 0) + 1

            status_counts[recommended] += 1
            self.conn.execute(
                """
                UPDATE translation_candidates
                SET qa_score = ?, qa_passed = ?, qa_flags_json = ?, review_status = ?
                WHERE candidate_id = ?
                """,
                (qa_score, 1 if qa_passed else 0, json.dumps(flags), recommended, cid),
            )

        self.conn.commit()
        return {
            "total_evaluated": len(rows),
            "status_counts": status_counts,
            "flag_counts": flag_counts,
        }

    def apply_linguist_review(
        self,
        candidate_id: int,
        new_status: str,
        reviewer_id: str,
        edited_text: str | None = None,
    ) -> None:
        if new_status not in {"approved", "needs_edit", "pending_review"}:
            raise ValueError(f"Invalid review_status: {new_status}")
        if edited_text is not None:
            self.conn.execute(
                """
                UPDATE translation_candidates
                SET candidate_text = ?, review_status = ?, reviewer_id = ?, reviewed_at = CURRENT_TIMESTAMP
                WHERE candidate_id = ?
                """,
                (edited_text, new_status, reviewer_id, candidate_id),
            )
        else:
            self.conn.execute(
                """
                UPDATE translation_candidates
                SET review_status = ?, reviewer_id = ?, reviewed_at = CURRENT_TIMESTAMP
                WHERE candidate_id = ?
                """,
                (new_status, reviewer_id, candidate_id),
            )
        self.conn.commit()

    def get_review_queue(self, statuses: tuple[str, ...] = ("pending_review", "needs_edit")) -> list[dict[str, Any]]:
        placeholders = ",".join("?" for _ in statuses)
        rows = self.conn.execute(
            f"""
            SELECT
                tc.candidate_id, ss.string_key, ss.source_text, ss.experiment_key,
                tc.target_locale, tc.variant_flag, tc.plural_category,
                tc.candidate_text, tc.mt_confidence, tc.qa_score, tc.qa_passed,
                tc.qa_flags_json, tc.review_status, l.direction
            FROM translation_candidates tc
            JOIN source_strings ss ON ss.string_id = tc.string_id
            JOIN locales l ON l.locale_code = tc.target_locale
            WHERE tc.review_status IN ({placeholders})
            ORDER BY tc.qa_score ASC, tc.candidate_id ASC
            """,
            statuses,
        ).fetchall()
        return [dict(r) for r in rows]

    def export_approved_bundles(
        self,
        output_root: str | Path,
        version_tag: str = "v1.0.0",
    ) -> list[dict[str, Any]]:
        """Export only QA-passed, linguist-approved strings into versioned JSON object-storage bundles."""
        root = Path(output_root) / version_tag
        root.mkdir(parents=True, exist_ok=True)

        rows = self.conn.execute(
            """
            SELECT
                tc.target_locale, tc.variant_flag, tc.plural_category,
                tc.candidate_text, ss.string_key, ss.plural_enabled,
                l.direction, l.script_code
            FROM translation_candidates tc
            JOIN source_strings ss ON ss.string_id = tc.string_id
            JOIN locales l ON l.locale_code = tc.target_locale
            WHERE tc.review_status = 'approved' AND tc.qa_passed = 1
            ORDER BY tc.variant_flag, tc.target_locale, ss.string_key, tc.plural_category
            """
        ).fetchall()

        grouped: dict[tuple[str, str], dict[str, Any]] = {}
        for r in rows:
            key = (str(r["variant_flag"]), str(r["target_locale"]))
            if key not in grouped:
                grouped[key] = {
                    "version": version_tag,
                    "locale": str(r["target_locale"]),
                    "variant": str(r["variant_flag"]),
                    "direction": str(r["direction"]),
                    "script": str(r["script_code"]),
                    "messages": {},
                }
            msgs = grouped[key]["messages"]
            s_key = str(r["string_key"])
            if r["plural_enabled"]:
                msgs.setdefault(s_key, {})[str(r["plural_category"])] = str(r["candidate_text"])
            else:
                msgs[s_key] = str(r["candidate_text"])

        manifests: list[dict[str, Any]] = []
        for (variant_flag, locale), payload in sorted(grouped.items()):
            variant_dir = root / variant_flag
            variant_dir.mkdir(parents=True, exist_ok=True)
            out_file = variant_dir / f"{locale}.json"
            encoded = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            out_file.write_bytes(encoded)
            checksum = hashlib.sha256(encoded).hexdigest()
            uri = f"s3://polyglot-i18n-bundles/{version_tag}/{variant_flag}/{locale}.json"
            msg_count = len(payload["messages"])

            self.conn.execute(
                """
                INSERT INTO published_bundles (
                    target_locale, version_tag, variant_flag, storage_uri, sha256_checksum, string_count
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(target_locale, version_tag, variant_flag) DO UPDATE SET
                    storage_uri = excluded.storage_uri,
                    sha256_checksum = excluded.sha256_checksum,
                    string_count = excluded.string_count,
                    published_at = CURRENT_TIMESTAMP
                """,
                (locale, version_tag, variant_flag, uri, checksum, msg_count),
            )
            manifests.append(
                {
                    "locale": locale,
                    "variant": variant_flag,
                    "direction": payload["direction"],
                    "string_count": msg_count,
                    "sha256": checksum,
                    "local_path": str(out_file),
                    "storage_uri": uri,
                }
            )

        self.conn.commit()
        manifest_path = root / "bundle_manifest.json"
        manifest_path.write_text(json.dumps(manifests, indent=2), encoding="utf-8")
        return manifests

    def get_readiness_summary(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM v_locale_readiness ORDER BY locale_code").fetchall()
        return [dict(r) for r in rows]
