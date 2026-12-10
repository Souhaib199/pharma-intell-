import type { ReactNode } from 'react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Banknote,
  Boxes,
  ClipboardCheck,
  Globe,
  LayoutDashboard,
  ListChecks,
  Tags,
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
      { key: 'nav.warehouse', icon: Boxes },
      { key: 'nav.actions', icon: ListChecks },
      { key: 'nav.quality', icon: ClipboardCheck },
      { key: 'nav.logistics', icon: Truck },
    ],
  },
  {
    section: 'nav.section_commerce',
    items: [
      { key: 'nav.orders', icon: ShoppingCart },
      { key: 'nav.pharmacies', icon: Store },
      { key: 'nav.pricing', icon: Tags },
      { key: 'nav.accounting', icon: Banknote },
      { key: 'nav.owner', icon: LayoutDashboard },
    ],
  },
];

function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn('size-7 shrink-0', className)} aria-hidden>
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
        className="flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium text-white/70 ring-1 ring-white/15 hover:bg-white/10 hover:text-white"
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
  masthead,
}: {
  children: ReactNode;
  title: string;
  subtitle?: string;
  activeNav: string;
  /** Counts beside a nav item, so a growing queue is visible from the rail. */
  badges?: Record<string, number>;
  /** The one figure this screen is about, carried in the masthead. */
  masthead?: ReactNode;
}) {
  const { t } = useTranslation();

  return (
    <div className="density-compact flex min-h-screen bg-board">
      {/* The rail is dark so the work surface reads as a sheet laid on a
          board. White rail against white cards gave eight competing edges
          and no centre of gravity. */}
      <aside className="hidden w-60 shrink-0 flex-col bg-navy-950 lg:flex">
        <div className="flex h-16 items-center gap-2.5 px-5">
          <BrandMark />
          <p className="truncate text-sm font-semibold tracking-tight text-white">
            {t('app.name')}
          </p>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-2">
          {NAV.map((group) => (
            <div key={group.section} className="mb-5">
              {/* Sentence case, not tracked-out capitals: this is a label,
                  not an ornament. */}
              <p className="px-2.5 pb-1.5 text-[0.6875rem] font-medium text-white/35">
                {t(group.section)}
              </p>
              <ul className="space-y-px">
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
                          'flex items-center gap-2.5 rounded-md px-2.5 py-[0.4375rem] text-[0.8125rem]',
                          active
                            ? 'bg-white/10 font-medium text-white'
                            : 'text-white/60 hover:bg-white/5 hover:text-white/90',
                        )}
                      >
                        <Icon
                          className={cn('size-4 shrink-0', active && 'text-brand-400')}
                          aria-hidden
                        />
                        <span className="truncate">{t(item.key)}</span>
                        {badge ? (
                          <span className="ms-auto rounded bg-sev-critical px-1.5 text-[0.6875rem] font-semibold text-white tabular-nums">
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

        <div className="p-3">
          <div className="flex items-center gap-2.5 rounded-lg bg-white/5 px-2.5 py-2">
            <div className="grid size-7 shrink-0 place-items-center rounded-md bg-brand-600 text-[0.6875rem] font-semibold text-white">
              AP
            </div>
            <div className="min-w-0">
              <p className="truncate text-xs font-medium text-white">AT PHARM</p>
              <p className="truncate text-[0.6875rem] text-white/45">Alger</p>
            </div>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* The masthead carries the rail's navy across the top, so the page
            has one anchor instead of a floating white header. */}
        <header className="flex min-h-16 shrink-0 items-center gap-4 bg-navy-950 px-5 py-3">
          <div className="flex items-center gap-2 lg:hidden">
            <BrandMark />
          </div>
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-base font-semibold tracking-tight text-white">{title}</h1>
            {subtitle ? <p className="truncate text-xs text-white/50">{subtitle}</p> : null}
          </div>
          {masthead}
          <LanguagePicker />
        </header>

        <main className="min-w-0 flex-1 overflow-y-auto p-5">{children}</main>
      </div>
    </div>
  );
}
