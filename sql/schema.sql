-- Polyglot i18n & Localization Platform Relational Schema
-- Compatible with MySQL 8.0+ and SQLite 3.x execution store

CREATE TABLE IF NOT EXISTS locales (
    locale_code VARCHAR(16) PRIMARY KEY,
    language_name VARCHAR(128) NOT NULL,
    native_name VARCHAR(128) NOT NULL,
    script_code VARCHAR(16) NOT NULL,
    direction VARCHAR(3) NOT NULL CHECK (direction IN ('ltr', 'rtl')),
    is_rtl INTEGER NOT NULL DEFAULT 0,
    plural_categories_json TEXT NOT NULL,
    default_currency VARCHAR(8) NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS source_strings (
    string_id INTEGER PRIMARY KEY AUTOINCREMENT,
    string_key VARCHAR(255) NOT NULL UNIQUE,
    source_locale VARCHAR(16) NOT NULL DEFAULT 'en',
    source_text TEXT NOT NULL,
    placeholders_json TEXT NOT NULL,
    plural_enabled INTEGER NOT NULL DEFAULT 0,
    domain VARCHAR(64) NOT NULL DEFAULT 'core_ui',
    max_length_ratio REAL NOT NULL DEFAULT 1.50,
    component_path VARCHAR(255),
    experiment_key VARCHAR(128),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS glossary_terms (
    term_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_term VARCHAR(128) NOT NULL,
    target_locale VARCHAR(16) NOT NULL,
    preferred_translation VARCHAR(255) NOT NULL,
    forbidden_pattern VARCHAR(255),
    case_sensitive INTEGER NOT NULL DEFAULT 0,
    UNIQUE (source_term, target_locale)
);

CREATE TABLE IF NOT EXISTS translation_candidates (
    candidate_id INTEGER PRIMARY KEY AUTOINCREMENT,
    string_id INTEGER NOT NULL,
    target_locale VARCHAR(16) NOT NULL,
    variant_flag VARCHAR(32) NOT NULL DEFAULT 'control',
    plural_category VARCHAR(16) NOT NULL DEFAULT 'other',
    candidate_text TEXT NOT NULL,
    mt_confidence REAL NOT NULL DEFAULT 0.0,
    qa_score REAL NOT NULL DEFAULT 0.0,
    qa_passed INTEGER NOT NULL DEFAULT 0,
    qa_flags_json TEXT NOT NULL DEFAULT '[]',
    review_status VARCHAR(32) NOT NULL DEFAULT 'pending_review'
        CHECK (review_status IN ('pending_review', 'approved', 'needs_edit')),
    reviewer_id VARCHAR(64),
    reviewed_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (string_id) REFERENCES source_strings (string_id),
    FOREIGN KEY (target_locale) REFERENCES locales (locale_code),
    UNIQUE (string_id, target_locale, variant_flag, plural_category)
);

CREATE TABLE IF NOT EXISTS qa_audit_logs (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER NOT NULL,
    check_name VARCHAR(64) NOT NULL,
    passed INTEGER NOT NULL,
    severity VARCHAR(16) NOT NULL CHECK (severity IN ('info', 'warning', 'blocker')),
    detail TEXT NOT NULL,
    checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (candidate_id) REFERENCES translation_candidates (candidate_id)
);

CREATE TABLE IF NOT EXISTS published_bundles (
    bundle_id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_locale VARCHAR(16) NOT NULL,
    version_tag VARCHAR(32) NOT NULL,
    variant_flag VARCHAR(32) NOT NULL DEFAULT 'control',
    storage_uri VARCHAR(512) NOT NULL,
    sha256_checksum VARCHAR(64) NOT NULL,
    string_count INTEGER NOT NULL,
    published_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (target_locale) REFERENCES locales (locale_code),
    UNIQUE (target_locale, version_tag, variant_flag)
);

CREATE INDEX IF NOT EXISTS idx_candidates_locale_status
    ON translation_candidates (target_locale, review_status);

CREATE INDEX IF NOT EXISTS idx_candidates_variant
    ON translation_candidates (variant_flag, qa_passed);

CREATE INDEX IF NOT EXISTS idx_audit_candidate
    ON qa_audit_logs (candidate_id, passed);

CREATE VIEW IF NOT EXISTS v_locale_readiness AS
SELECT
    l.locale_code,
    l.direction,
    COUNT(tc.candidate_id) AS total_candidates,
    SUM(CASE WHEN tc.review_status = 'approved' THEN 1 ELSE 0 END) AS approved_count,
    SUM(CASE WHEN tc.review_status = 'pending_review' THEN 1 ELSE 0 END) AS pending_review_count,
    SUM(CASE WHEN tc.review_status = 'needs_edit' THEN 1 ELSE 0 END) AS needs_edit_count,
    ROUND(AVG(tc.qa_score), 4) AS avg_qa_score
FROM locales l
LEFT JOIN translation_candidates tc ON l.locale_code = tc.target_locale
GROUP BY l.locale_code, l.direction;
