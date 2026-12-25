import type { Direction, PluralCategory } from "../../../i18n_sdk/ts/localeEngine";

export type ReviewStatus = "pending_review" | "approved" | "needs_edit";

export interface TranslationCandidateItem {
  candidate_id: number;
  string_key: string;
  source_text: string;
  target_locale: string;
  variant_flag: string;
  plural_category: PluralCategory;
  candidate_text: string;
  mt_confidence: number;
  qa_score: number;
  qa_passed: boolean;
  qa_flags: string[];
  review_status: ReviewStatus;
  direction: Direction;
  experiment_key?: string | null;
}

export interface LocaleReadinessMetric {
  locale_code: string;
  direction: Direction;
  total_candidates: number;
  approved_count: number;
  pending_review_count: number;
  needs_edit_count: number;
  avg_qa_score: number;
  bundle_ready: boolean;
}

export type TranslateFn = (key: string, params?: Record<string, string | number>) => string;
