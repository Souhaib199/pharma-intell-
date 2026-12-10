import type { ReactNode } from 'react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Banknote,
  Boxes,
  ClipboardCheck,
  Globe,
  ListChecks,
  PackageCheck,
  ShoppingCart,
  Store,
  Truck,
} from 'lucide-react';

import { cn } from '../lib/cn';
import { LANGUAGES, type Language, applyLanguage } from '../lib/i18n';

const NAV = [
  {
    section: 'nav.section_operations',
    items: [
      { key: 'nav.receiving', icon: PackageCheck },
      { key: 'nav.actions', icon: ListChecks },
      { key: 'nav.quality', icon: ClipboardCheck },
      { key: 'nav.inventory', icon: Boxes },
      { key: 'nav.logistics', icon: Truck },
    ],
  },
  {
    section: 'nav.section_commerce',
    items: [
      { key: 'nav.orders', icon: ShoppingCart },
      { key: 'nav.pharmacies', icon: Store },
      { key: 'nav.finance', icon: Banknote },
    ],
  },
];

function BrandMark() {
  return (
    <svg viewBox="0 0 32 32" className="size-7 shrink-0" aria-hidden>
      <rect x="2" y="11" width="28" height="10" rx="5" fill="#0c5bd6" />
      <path d="M16 11h9a5 5 0 0 1 0 10h-9z" fill="#22c55e" />
      <circle cx="9" cy="16" r="2" fill="#fff" opacity=".9" />
    </svg>
  );
}

function LanguagePicker() {
  const { i18n } = useTranslation();
  const [open, setOpen] = useState(false);
  const current = (i18n.language as Language) in LANGUAGES ? (i18n.language as Language) : 'ar';

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium text-ink-600 ring-1 ring-ink-200 hover:bg-ink-50"
      >
        <Globe className="size-3.5" aria-hidden />
        {LANGUAGES[current].label}
      </button>
      {open ? (
        <ul className="absolute end-0 z-40 mt-1 w-36 rounded-lg bg-white py-1 shadow-(--shadow-raise) ring-1 ring-ink-200">
          {(Object.keys(LANGUAGES) as Language[]).map((lang) => (
            <li key={lang}>
              <button
                type="button"
                onClick={() => {
                  void i18n.changeLanguage(lang);
                  applyLanguage(lang);
                  setOpen(false);
                }}
                className={cn(
                  'w-full px-3 py-1.5 text-start text-sm hover:bg-brand-50',
                  lang === current ? 'font-semibold text-brand-700' : 'text-ink-700',
                )}
              >
                {LANGUAGES[lang].label}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export function AppShell({
  children,
  title,
  subtitle,
  activeNav,
  badges,
}: {
  children: ReactNode;
  title: string;
  subtitle?: string;
  activeNav: string;
  /** Counts beside a nav item. The overdue total belongs where someone
      walking past the screen can see it without opening the queue. */
  badges?: Record<string, number>;
}) {
  const { t } = useTranslation();

  return (
    <div className="density-compact flex min-h-screen bg-ink-50">
      {/* Sidebar. Uses logical properties, so it sits right in RTL and left in LTR. */}
      <aside className="hidden w-60 shrink-0 flex-col border-e border-ink-200 bg-white lg:flex">
        <div className="flex h-14 items-center gap-2 border-b border-ink-100 px-4">
          <BrandMark />
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-ink-900">{t('app.name')}</p>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto px-2 py-3">
          {NAV.map((group) => (
            <div key={group.section} className="mb-4">
              <p className="px-2 pb-1 text-[0.6875rem] font-semibold tracking-wide text-ink-400 uppercase">
                {t(group.section)}
              </p>
              <ul className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const active = item.key === activeNav;
                  const badge = badges?.[item.key];
                  return (
                    <li key={item.key}>
                      <a
                        href="#"
                        aria-current={active ? 'page' : undefined}
                        className={cn(
                          'flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[0.8125rem]',
                          active
                            ? 'bg-brand-600 font-medium text-white'
                            : 'text-ink-600 hover:bg-ink-100',
                        )}
                      >
                        <Icon className="size-4 shrink-0" aria-hidden />
                        <span className="truncate">{t(item.key)}</span>
                        {badge ? (
                          <span
                            className={cn(
                              'ms-auto rounded-full px-1.5 text-[0.6875rem] font-semibold tabular-nums',
                              active ? 'bg-white/20 text-white' : 'bg-danger-100 text-danger-700',
                            )}
                          >
                            <bdi>{badge}</bdi>
                          </span>
                        ) : null}
                      </a>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>

        <div className="border-t border-ink-100 p-3">
          <div className="flex items-center gap-2 rounded-lg bg-ink-50 px-2.5 py-2">
            <div className="grid size-7 shrink-0 place-items-center rounded-full bg-brand-600 text-[0.6875rem] font-semibold text-white">
              AP
            </div>
            <div className="min-w-0">
              <p className="truncate text-xs font-medium text-ink-900">AT PHARM</p>
              <p className="truncate text-[0.6875rem] text-ink-500">Alger</p>
            </div>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-ink-200 bg-white px-4">
          <div className="flex items-center gap-2 lg:hidden">
            <BrandMark />
          </div>
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-sm font-semibold text-ink-900">{title}</h1>
            {subtitle ? <p className="truncate text-xs text-ink-500">{subtitle}</p> : null}
          </div>
          <LanguagePicker />
        </header>

        <main className="min-w-0 flex-1 overflow-y-auto p-4">{children}</main>
      </div>
    </div>
  );
}
