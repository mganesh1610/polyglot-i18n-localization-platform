import { describe, it } from "node:test";
import assert from "node:assert/strict";

import {
  formatCurrency,
  formatDate,
  formatIcuPlural,
  formatNumber,
  getCurrencyFractionDigits,
  getLocaleDirection,
  getLocaleLayoutMetadata,
  resolvePluralCategory,
} from "../../i18n_sdk/ts/localeEngine.ts";

describe("TypeScript ICU & CLDR LocaleEngine", () => {
  it("resolves RTL and LTR directionality and script metadata across 14 locales", () => {
    const rtlLocales = ["ar", "he", "fa", "ur"];
    const ltrLocales = ["en", "es", "fr", "de", "ja", "hi", "zh-Hans", "pt-BR", "ko", "ru"];

    for (const loc of rtlLocales) {
      assert.equal(getLocaleDirection(loc), "rtl");
      const meta = getLocaleLayoutMetadata(loc);
      assert.equal(meta.isRtl, true);
      assert.equal(meta.dir, "rtl");
    }

    for (const loc of ltrLocales) {
      assert.equal(getLocaleDirection(loc), "ltr");
      const meta = getLocaleLayoutMetadata(loc);
      assert.equal(meta.isRtl, false);
      assert.equal(meta.dir, "ltr");
    }

    assert.equal(getLocaleLayoutMetadata("zh-Hans").script, "Hans");
    assert.equal(getLocaleLayoutMetadata("he").script, "Hebr");
  });

  it("enforces CLDR currency fractional precision (JPY=0, USD=2, KWD=3)", () => {
    assert.equal(getCurrencyFractionDigits("JPY"), 0);
    assert.equal(getCurrencyFractionDigits("USD"), 2);
    assert.equal(getCurrencyFractionDigits("KWD"), 3);

    const jpy = formatCurrency("ja", 1250, "JPY");
    assert.match(jpy, /1,250/);
    assert.doesNotMatch(jpy, /\.00/);

    const usd = formatCurrency("en", 1250.5, "USD");
    assert.equal(usd, "$1,250.50");

    const kwdRtl = formatCurrency("ar", 12.5, "KWD");
    assert.ok(kwdRtl.startsWith("\u2066") && kwdRtl.endsWith("\u2069"));
    assert.match(kwdRtl, /12[.,\u066b]500/);
  });

  it("resolves CLDR cardinal plural categories for English, Arabic, Russian, and Japanese", () => {
    assert.equal(resolvePluralCategory("en", 1), "one");
    assert.equal(resolvePluralCategory("en", 2), "other");

    assert.equal(resolvePluralCategory("ar", 0), "zero");
    assert.equal(resolvePluralCategory("ar", 1), "one");
    assert.equal(resolvePluralCategory("ar", 2), "two");
    assert.equal(resolvePluralCategory("ar", 5), "few");
    assert.equal(resolvePluralCategory("ar", 11), "many");
    assert.equal(resolvePluralCategory("ar", 100), "other");

    assert.equal(resolvePluralCategory("ru", 21), "one");
    assert.equal(resolvePluralCategory("ru", 22), "few");
    assert.equal(resolvePluralCategory("ru", 25), "many");

    assert.equal(resolvePluralCategory("ja", 1), "other");
    assert.equal(resolvePluralCategory("ja", 5), "other");
  });

  it("formats locale numbers, dates, and RTL-isolated ICU plural templates", () => {
    assert.equal(formatNumber("de", 12345.67), "12.345,67");
    const enDate = formatDate("en", "2026-08-15T00:00:00Z");
    assert.match(enDate, /2026/);

    const arMsg = formatIcuPlural(
      "ar",
      {
        zero: "لا توجد عناصر في {workspace}",
        one: "عنصر واحد في {workspace}",
        two: "عنصران في {workspace}",
        few: "{count} عناصر في {workspace}",
        many: "{count} عنصرًا في {workspace}",
        other: "{count} عنصر في {workspace}",
      },
      { count: 5, workspace: "Polyglot" },
    );

    assert.ok(arMsg.includes("\u2066Polyglot\u2069"));
    assert.ok(arMsg.includes("5") || arMsg.includes("٥"));
  });
});
