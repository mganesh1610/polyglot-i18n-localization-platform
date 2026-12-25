import React from "react";
import type { LocaleReadinessMetric, TranslateFn } from "../types/localization";

export interface ExperimentReadinessPanelProps {
  experimentKey: string;
  metrics: LocaleReadinessMetric[];
  t: TranslateFn;
}

export const ExperimentReadinessPanel: React.FC<ExperimentReadinessPanelProps> = ({
  experimentKey,
  metrics,
  t,
}) => {
  const readyLocales = metrics.filter((m) => m.bundle_ready).length;

  return (
    <section aria-label={t("experiment.panel.aria_label")} className="experiment-readiness-panel">
      <header className="panel-header">
        <h2>{t("experiment.panel.title", { experimentKey })}</h2>
        <span>{t("experiment.panel.ready_count", { ready: readyLocales, total: metrics.length })}</span>
      </header>

      <table className="readiness-table">
        <thead>
          <tr>
            <th>{t("experiment.col.locale")}</th>
            <th>{t("experiment.col.direction")}</th>
            <th>{t("experiment.col.approved")}</th>
            <th>{t("experiment.col.pending")}</th>
            <th>{t("experiment.col.qa_score")}</th>
            <th>{t("experiment.col.status")}</th>
          </tr>
        </thead>
        <tbody>
          {metrics.map((row) => (
            <tr key={row.locale_code} data-ready={row.bundle_ready}>
              <td>{row.locale_code}</td>
              <td>{row.direction.toUpperCase()}</td>
              <td>{row.approved_count}/{row.total_candidates}</td>
              <td>{row.pending_review_count + row.needs_edit_count}</td>
              <td>{Math.round(row.avg_qa_score * 100)}%</td>
              <td>
                {row.bundle_ready
                  ? t("experiment.status.ready")
                  : t("experiment.status.blocked")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
};
