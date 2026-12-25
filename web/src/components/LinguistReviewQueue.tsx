import React, { useMemo, useState } from "react";
import type { ReviewStatus, TranslateFn, TranslationCandidateItem } from "../types/localization";

export interface LinguistReviewQueueProps {
  candidates: TranslationCandidateItem[];
  t: TranslateFn;
  onApprove: (candidateId: number, editedText?: string) => void;
  onRequestEdit: (candidateId: number) => void;
}

export const LinguistReviewQueue: React.FC<LinguistReviewQueueProps> = ({
  candidates,
  t,
  onApprove,
  onRequestEdit,
}) => {
  const [statusFilter, setStatusFilter] = useState<ReviewStatus | "all">("all");
  const [draftEdits, setDraftEdits] = useState<Record<number, string>>({});

  const visibleCandidates = useMemo(() => {
    if (statusFilter === "all") {
      return candidates;
    }
    return candidates.filter((item) => item.review_status === statusFilter);
  }, [candidates, statusFilter]);

  return (
    <section aria-label={t("review.queue.aria_label")} className="linguist-review-queue">
      <header className="queue-header">
        <h2>{t("review.queue.title")}</h2>
        <div className="queue-filters">
          {(["all", "pending_review", "needs_edit", "approved"] as const).map((status) => (
            <button
              key={status}
              type="button"
              onClick={() => setStatusFilter(status)}
              data-active={statusFilter === status}
            >
              {t(`review.status.${status}`)}
            </button>
          ))}
        </div>
      </header>

      <div className="queue-list">
        {visibleCandidates.map((item) => {
          const currentDraft = draftEdits[item.candidate_id] ?? item.candidate_text;
          return (
            <article key={item.candidate_id} className="review-card">
              <div className="review-meta">
                <code>{item.string_key}</code>
                <span>{item.target_locale}</span>
                <span>{item.variant_flag}</span>
                <span>{item.plural_category}</span>
                <span>{t("review.score.badge", { score: Math.round(item.qa_score * 100) })}</span>
              </div>

              <div className="diff-grid">
                <div className="diff-pane" dir="ltr">
                  <span className="diff-label">{t("review.diff.source")}</span>
                  <p>{item.source_text}</p>
                </div>
                <div className="diff-pane" dir={item.direction}>
                  <span className="diff-label">{t("review.diff.target")}</span>
                  <textarea
                    aria-label={t("review.editor.aria_label")}
                    value={currentDraft}
                    dir={item.direction}
                    onChange={(e) =>
                      setDraftEdits((prev) => ({ ...prev, [item.candidate_id]: e.target.value }))
                    }
                  />
                </div>
              </div>

              {item.qa_flags.length > 0 && (
                <ul className="lint-warnings">
                  {item.qa_flags.map((flag) => (
                    <li key={flag}>{t(`qa.flag.${flag}`)}</li>
                  ))}
                </ul>
              )}

              <footer className="review-actions">
                <button
                  type="button"
                  onClick={() => onApprove(item.candidate_id, currentDraft)}
                >
                  {t("review.action.approve")}
                </button>
                <button
                  type="button"
                  onClick={() => onRequestEdit(item.candidate_id)}
                >
                  {t("review.action.needs_edit")}
                </button>
              </footer>
            </article>
          );
        })}
      </div>
    </section>
  );
};
