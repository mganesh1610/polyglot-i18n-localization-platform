/**
 * TypeScript / Node ICU & CLDR Locale Engine.
 * Handles numbers, currency fractional precision, dates, CLDR plural categories,
 * RTL/LTR directionality metadata, and Unicode Bidirectional Isolates.
 */

export type Direction = "rtl" | "ltr";
export type PluralCategory = "zero" | "one" | "two" | "few" | "many" | "other";

export interface LocaleLayoutMetadata {
  locale: string;
  dir: Direction;
  isRtl: boolean;
  script: string;
}

const RTL_BASES = new Set(["ar", "he", "fa", "ur"]);

const CURRENCY_DIGITS: Record<string, number> = {
  JPY: 0,
  KRW: 0,
  VND: 0,
  CLP: 0,
  KWD: 3,
  BHD: 3,
  OMR: 3,
  JOD: 3,
  USD: 2,
  EUR: 2,
  GBP: 2,
  INR: 2,
  BRL: 2,
  CNY: 2,
  RUB: 2,
  SAR: 2,
  ILS: 2,
};

const LRI = "\u2066";
const PDI = "\u2069";

export function getLocaleDirection(locale: string): Direction {
  const base = locale.replace("_", "-").split("-")[0].toLowerCase();
  return RTL_BASES.has(base) ? "rtl" : "ltr";
}

export function getLocaleLayoutMetadata(locale: string): LocaleLayoutMetadata {
  const dir = getLocaleDirection(locale);
  const base = locale.replace("_", "-").split("-")[0].toLowerCase();
  const scriptMap: Record<string, string> = {
    ar: "Arab",
    fa: "Arab",
    ur: "Arab",
    he: "Hebr",
    ja: "Jpan",
    ko: "Hang",
    ru: "Cyrl",
    hi: "Deva",
    zh: "Hans",
  };
  return {
    locale,
    dir,
    isRtl: dir === "rtl",
    script: locale.includes("Hans") ? "Hans" : scriptMap[base] ?? "Latn",
  };
}

export function getCurrencyFractionDigits(currencyCode: string): number {
  return CURRENCY_DIGITS[currencyCode.toUpperCase()] ?? 2;
}

export function resolvePluralCategory(
  locale: string,
  count: number,
  type: "cardinal" | "ordinal" = "cardinal",
): PluralCategory {
  const rules = new Intl.PluralRules(locale, { type });
  return rules.select(count) as PluralCategory;
}

export function formatNumber(
  locale: string,
  value: number,
  options?: Intl.NumberFormatOptions,
): string {
  return new Intl.NumberFormat(locale, options).format(value);
}

export function formatCurrency(
  locale: string,
  amount: number,
  currencyCode: string,
): string {
  const code = currencyCode.toUpperCase();
  const digits = getCurrencyFractionDigits(code);
  const formatted = new Intl.NumberFormat(locale, {
    style: "currency",
    currency: code,
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(amount);

  if (getLocaleDirection(locale) === "rtl") {
    return `${LRI}${formatted}${PDI}`;
  }
  return formatted;
}

export function formatDate(
  locale: string,
  isoDate: string | Date,
  dateStyle: "short" | "medium" | "long" = "medium",
): string {
  const dt = typeof isoDate === "string" ? new Date(isoDate) : isoDate;
  return new Intl.DateTimeFormat(locale, { dateStyle, timeZone: "UTC" }).format(dt);
}

export function wrapRtlIsolate(token: string): string {
  if (token.startsWith(LRI) && token.endsWith(PDI)) {
    return token;
  }
  return `${LRI}${token}${PDI}`;
}

export function formatIcuPlural(
  locale: string,
  templates: Partial<Record<PluralCategory, string>> & { other: string },
  params: Record<string, string | number>,
  countKey = "count",
): string {
  const rawCount = Number(params[countKey] ?? 0);
  const category = resolvePluralCategory(locale, rawCount);
  const template = templates[category] ?? templates.other;
  const isRtl = getLocaleDirection(locale) === "rtl";

  return template.replace(/\{([a-zA-Z0-9_]+)\}/g, (_full, key: string) => {
    const value = params[key];
    if (value === undefined) {
      return `{${key}}`;
    }
    const rendered = typeof value === "number" ? formatNumber(locale, value) : String(value);
    if (isRtl && /[A-Za-z0-9$€£¥₹]/.test(rendered)) {
      return wrapRtlIsolate(rendered);
    }
    return rendered;
  });
}
