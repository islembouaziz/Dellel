import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { I18nManager, Platform } from "react-native";
import { ar, CATEGORIES, CITIES, fr, TranslationKey } from "./translations";

export type Lang = "fr" | "ar";

const STORAGE_KEY = "dellel.lang";
const dictionaries: Record<Lang, Record<TranslationKey, string>> = { fr, ar };

interface I18nValue {
  lang: Lang;
  isRTL: boolean;
  setLang: (lang: Lang) => void;
  toggleLang: () => void;
  /** Translate a key; `{name}` placeholders are filled from params. */
  t: (key: TranslationKey, params?: Record<string, string | number>) => string;
  /** Singular/plural variant: uses `<base>.one` when n === 1 else `<base>.other`. */
  tn: (base: string, n: number, params?: Record<string, string | number>) => string;
  /** Display label for a stored category / city value (stored values stay French). */
  categoryLabel: (value: string) => string;
  cityLabel: (value: string) => string;
  /** Backend alert messages are French; translate the ones we know. */
  alertMessage: (message: string) => string;
  formatDate: (iso: string) => string;
  formatDateTime: (iso: string) => string;
}

const I18nContext = createContext<I18nValue | null>(null);

function readStoredLang(): Lang {
  try {
    if (Platform.OS === "web" && typeof localStorage !== "undefined") {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === "fr" || saved === "ar") return saved;
    }
  } catch {
    /* storage unavailable: fall back to French */
  }
  return "fr";
}

function fill(template: string, params?: Record<string, string | number>) {
  if (!params) return template;
  return template.replace(/\{(\w+)\}/g, (m, k) => (k in params ? String(params[k]) : m));
}

const FIELD_LABELS_AR: Record<string, string> = {
  "Titre de l'offre": "عنوان العرض",
  "Produits concernés": "المنتجات المعنية",
  "Prix ou remise": "السعر أو التخفيض",
  "Date de début": "تاريخ البداية",
  "Date de fin": "تاريخ النهاية",
};

function translateAlertToArabic(message: string): string {
  if (message.startsWith("Mot 'gratuit'")) return "استُعملت كلمة «مجاني» رغم أن الشراء مشروط";
  let m = message.match(/^Superlatif non vérifiable : (.+)$/);
  if (m) return `عبارة تفضيل لا يمكن إثباتها: ${m[1]}`;
  m = message.match(/^Nombre absent de l'entrée : (.+)$/);
  if (m) return `رقم غير موجود في النص الأصلي: ${m[1]}`;
  m = message.match(/^Champ à compléter : (.+)$/);
  if (m) return `حقل للإكمال: ${FIELD_LABELS_AR[m[1]] ?? m[1]}`;
  return message;
}

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>(readStoredLang);
  const isRTL = lang === "ar";

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    try {
      if (Platform.OS === "web" && typeof localStorage !== "undefined") {
        localStorage.setItem(STORAGE_KEY, next);
      }
    } catch {
      /* ignore */
    }
  }, []);

  // Web: keep <html lang dir> in sync so scrollbars, inputs and text selection follow.
  useEffect(() => {
    if (Platform.OS === "web" && typeof document !== "undefined") {
      document.documentElement.lang = lang;
      document.documentElement.dir = isRTL ? "rtl" : "ltr";
    } else {
      // Native: lets Yoga flip start/end; the root view also sets `direction` explicitly.
      I18nManager.allowRTL(true);
    }
  }, [lang, isRTL]);

  const value = useMemo<I18nValue>(() => {
    const dict = dictionaries[lang];
    const locale = lang === "ar" ? "ar-TN-u-nu-latn" : "fr-FR"; // keep Latin digits in Arabic
    const t: I18nValue["t"] = (key, params) => fill(dict[key] ?? fr[key] ?? key, params);
    return {
      lang,
      isRTL,
      setLang,
      toggleLang: () => setLang(lang === "fr" ? "ar" : "fr"),
      t,
      tn: (base, n, params) =>
        t(`${base}.${n === 1 ? "one" : "other"}` as TranslationKey, { n, ...params }),
      categoryLabel: (v) => (lang === "ar" ? CATEGORIES.find((c) => c.value === v)?.ar ?? v : v),
      cityLabel: (v) => (lang === "ar" ? CITIES.find((c) => c.value === v)?.ar ?? v : v),
      alertMessage: (msg) => (lang === "ar" ? translateAlertToArabic(msg) : msg),
      formatDate: (iso) =>
        new Date(iso).toLocaleDateString(locale, { day: "2-digit", month: "long", year: "numeric" }),
      formatDateTime: (iso) => new Date(iso).toLocaleString(locale),
    };
  }, [lang, isRTL, setLang]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used inside <LanguageProvider>");
  return ctx;
}

export { CATEGORIES, CITIES, EXAMPLES } from "./translations";
