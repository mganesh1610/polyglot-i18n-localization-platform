import React, { useState } from "react";
import {
  formatCurrency,
  formatDate,
  formatIcuPlural,
  formatNumber,
  getLocaleLayoutMetadata,
  resolvePluralCategory,
  type Direction,
  type PluralCategory,
} from "../../../i18n_sdk/ts/localeEngine";
import type { TranslateFn } from "../types/localization";

export interface LocalePreviewCardProps {
  locale: string;
  currencyCode: string;
  sampleAmount: number;
  sampleCount: number;
  sampleDateIso: string;
  pluralTemplates: Partial<Record<PluralCategory, string>> & { other: string };
  t: TranslateFn;
}

export const LocalePreviewCard: React.FC<LocalePreviewCardProps> = ({
  locale,
  currencyCode,
  sampleAmount,
  sampleCount,
  sampleDateIso,
  pluralTemplates,
  t,
}) => {
  const layout = getLocaleLayoutMetadata(locale);
  const [dirOverride, setDirOverride] = useState<Direction | null>(null);
  const activeDir: Direction = dirOverride ?? layout.dir;
  const resolvedPlural = resolvePluralCategory(locale, sampleCount);

  return (
    <section
      className="locale-preview-card"
      dir={activeDir}
      data-locale={locale}
      data-script={layout.script}
    >
      <header className="preview-header">
        <h3>{t("preview.card.title", { locale })}</h3>
        <button
          type="button"
          onClick={() => setDirOverride(activeDir === "rtl" ? "ltr" : "rtl")}
        >
          {t("preview.toggle.direction", { dir: activeDir.toUpperCase() })}
        </button>
      </header>

      <dl className="preview-metrics">
        <div>
          <dt>{t("preview.field.number")}</dt>
          <dd>{formatNumber(locale, sampleAmount)}</dd>
        </div>
        <div>
          <dt>{t("preview.field.currency")}</dt>
          <dd>{formatCurrency(locale, sampleAmount, currencyCode)}</dd>
        </div>
        <div>
          <dt>{t("preview.field.date")}</dt>
          <dd>{formatDate(locale, sampleDateIso)}</dd>
        </div>
        <div>
          <dt>{t("preview.field.plural_category")}</dt>
          <dd>{resolvedPlural}</dd>
        </div>
        <div>
          <dt>{t("preview.field.rendered_message")}</dt>
          <dd>
            {formatIcuPlural(locale, pluralTemplates, {
              count: sampleCount,
              currency: currencyCode,
            })}
          </dd>
        </div>
      </dl>
    </section>
  );
};
