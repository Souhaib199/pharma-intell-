import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

import ar from './ar.json';
import en from './en.json';
import fr from './fr.json';

export const LANGUAGES = {
  ar: { label: 'العربية', dir: 'rtl' as const },
  fr: { label: 'Français', dir: 'ltr' as const },
  en: { label: 'English', dir: 'ltr' as const },
};

export type Language = keyof typeof LANGUAGES;

const STORAGE_KEY = 'medixos.lang';

export function storedLanguage(): Language {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved && saved in LANGUAGES) return saved as Language;
  } catch {
    // private browsing, embedded webview: fall through to the default
  }
  return 'ar';
}

/** Direction is applied to <html>, so logical CSS properties flip everywhere. */
export function applyLanguage(lang: Language) {
  const { dir } = LANGUAGES[lang];
  document.documentElement.lang = lang;
  document.documentElement.dir = dir;
  try {
    localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    // ignore
  }
}

void i18n.use(initReactI18next).init({
  resources: { ar: { t: ar }, fr: { t: fr }, en: { t: en } },
  lng: storedLanguage(),
  fallbackLng: 'fr',
  defaultNS: 't',
  interpolation: { escapeValue: false },
});

applyLanguage(storedLanguage());

export default i18n;
