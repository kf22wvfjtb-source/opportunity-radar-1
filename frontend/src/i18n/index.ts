import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./en";
import zh from "./zh";

declare global {
  interface Window {
    __PRERENDER_INJECTED?: Record<string, unknown>;
  }
}

// Try to get language from stored user preferences, then browser locale
function getInitialLanguage(): string {
  // During prerendering, default to Chinese (primary market)
  if (typeof window !== "undefined" && window.__PRERENDER_INJECTED) {
    return (window.__PRERENDER_INJECTED as { lang?: string }).lang || "zh";
  }
  try {
    const stored = localStorage.getItem("user");
    if (stored) {
      const user = JSON.parse(stored);
      if (user.language) return user.language;
    }
  } catch {
    // ignore
  }
  // Default to browser language; treat any zh variant as "zh"
  const browserLang = typeof navigator !== "undefined" ? (navigator.language || "") : "";
  return browserLang.startsWith("zh") ? "zh" : "en";
}

i18n.use(initReactI18next).init({
  resources: { en, zh },
  lng: getInitialLanguage(),
  fallbackLng: "en",
  interpolation: {
    escapeValue: false,
  },
});

export default i18n;
