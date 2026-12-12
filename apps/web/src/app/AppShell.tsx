import type { ReactNode } from 'react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { NavLink, useLocation } from 'react-router-dom';
import {
  Banknote,
  Boxes,
  ClipboardCheck,
  ClipboardList,
  FileBadge,
  FileUp,
  Globe,
  Hourglass,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  X,
  Tags,
  Trash2,
  PackageCheck,
  PackagePlus,
  Pill,
  Store,
  Truck,
  ShoppingCart,
  Building2,
  ShieldCheck,
  Users,
  Warehouse,
  ScrollText,
  HandCoins,
} from 'lucide-react';

import { cn } from '../lib/cn';
import { LANGUAGES, type Language, applyLanguage } from '../lib/i18n';
import { useAuth } from '../features/auth/AuthProvider';
import { fullName, initials, visibleNav } from '../features/auth/session';

type NavGroups = ReturnType<typeof visibleNav>;

/** Icons sit here rather than in the nav table: routing should not import art. */
const ICONS: Record<string, typeof Boxes> = {
  'nav.receiving': PackageCheck,
  'nav.warehouse': Boxes,
  'nav.actions': ListChecks,
  'nav.quality': ClipboardCheck,
  'nav.near_expiry': Hourglass,
  'nav.reorder': PackagePlus,
  'nav.destructions': Trash2,
  'nav.documents': FileBadge,
  'nav.products': Pill,
  'nav.pharmacies': Store,
  'nav.suppliers': Truck,
  'nav.imports': FileUp,
  'nav.orders': ShoppingCart,
  'nav.purchase_orders': ClipboardList,
  'nav.pricing': Tags,
  'nav.accounting': Banknote,
  'nav.payments': HandCoins,
  'nav.owner': LayoutDashboard,
  'nav.company': Building2,
  'nav.users': Users,
  'nav.roles': ShieldCheck,
  'nav.depots': Warehouse,
  'nav.audit': ScrollText,
};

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

/** The signed-in person, and the way out. */
function AccountBlock() {
  const { t } = useTranslation();
  const { state, signOut } = useAuth();
  if (state.status !== 'authenticated') return null;
  const { session } = state;

  return (
    <div className="flex items-center gap-1 rounded-lg bg-white/5 p-1">
      {/* Their own account is open to everyone, so it hangs off their name
          rather than taking a line in a menu built from permissions. */}
      <NavLink
        to="/account"
        title={t('account.page_title')}
        className={({ isActive }) =>
          cn(
            'flex min-w-0 flex-1 items-center gap-2.5 rounded-md px-1.5 py-1 hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white/40',
            isActive && 'bg-white/10',
          )
        }
      >
        <span className="grid size-7 shrink-0 place-items-center rounded-md bg-brand-600 text-[0.6875rem] font-semibold text-white">
          <bdi>{initials(session)}</bdi>
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-xs font-medium text-white" dir="auto">
            {fullName(session)}
          </span>
          <span className="block truncate text-[0.6875rem] text-white/45">
            {t('account.my_account')}
          </span>
        </span>
      </NavLink>
      <button
        type="button"
        onClick={() => void signOut()}
        title={t('auth.sign_out')}
        aria-label={t('auth.sign_out')}
        className="grid size-7 shrink-0 place-items-center rounded-md text-white/45 hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white/40"
      >
        <LogOut className="size-3.5 flip-rtl" aria-hidden />
      </button>
    </div>
  );
}

/**
 * Only screens this account holds. An administrator sees everything here and
 * still cannot order medicines: ordering lives in the portal realm, behind a
 * login they do not have.
 */
function NavList({ groups, badges }: { groups: NavGroups; badges?: Record<string, number> }) {
  const { t } = useTranslation();
  return (
    <nav className="flex-1 overflow-y-auto px-3 py-2">
      {groups.map((group) => (
        <div key={group.section} className="mb-5">
          {/* Sentence case, not tracked-out capitals: this is a label,
              not an ornament. */}
          <p className="px-2.5 pb-1.5 text-[0.6875rem] font-medium text-white/35">
            {t(group.section)}
          </p>
          <ul className="space-y-px">
            {group.items.map((item) => {
              const Icon = ICONS[item.key] ?? Boxes;
              const badge = badges?.[item.key];
              return (
                <li key={item.key}>
                  <NavLink
                    to={item.path}
                    className={({ isActive }) =>
                      cn(
                        'flex items-center gap-2.5 rounded-md px-2.5 py-[0.4375rem] text-[0.8125rem]',
                        isActive
                          ? 'bg-white/10 font-medium text-white'
                          : 'text-white/60 hover:bg-white/5 hover:text-white/90',
                      )
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <Icon
                          className={cn('size-4 shrink-0', isActive && 'text-brand-400')}
                          aria-hidden
                        />
                        <span className="truncate">{t(item.key)}</span>
                        {badge ? (
                          <span className="ms-auto rounded bg-sev-critical px-1.5 text-[0.6875rem] font-semibold text-white tabular-nums">
                            <bdi>{badge}</bdi>
                          </span>
                        ) : null}
                      </>
                    )}
                  </NavLink>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

/**
 * The same menu for screens narrower than the rail. Without it a phone showed
 * one page and no way to any other, or out.
 */
function MobileMenu({ groups, badges }: { groups: NavGroups; badges?: Record<string, number> }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const location = useLocation();

  // Following a link closes the menu, and so does Escape.
  useEffect(() => setOpen(false), [location.pathname]);
  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label={t('nav.open_menu')}
        aria-expanded={open}
        className="grid size-9 shrink-0 place-items-center rounded-lg text-white/80 ring-1 ring-white/15 hover:bg-white/10 hover:text-white lg:hidden"
      >
        <Menu className="size-5" aria-hidden />
      </button>
      {open ? (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true">
          <button
            type="button"
            aria-label={t('nav.close_menu')}
            onClick={() => setOpen(false)}
            className="absolute inset-0 bg-navy-950/60"
          />
          <aside className="absolute inset-y-0 start-0 flex w-72 max-w-[85vw] flex-col bg-navy-950 shadow-xl">
            <div className="flex h-16 items-center gap-2.5 px-5">
              <BrandMark />
              <p className="min-w-0 flex-1 truncate text-sm font-semibold tracking-tight text-white">
                {t('app.name')}
              </p>
              <button
                type="button"
                onClick={() => setOpen(false)}
                aria-label={t('nav.close_menu')}
                className="grid size-8 place-items-center rounded-md text-white/60 hover:bg-white/10 hover:text-white"
              >
                <X className="size-4" aria-hidden />
              </button>
            </div>
            <NavList groups={groups} badges={badges} />
            <div className="p-3">
              <AccountBlock />
            </div>
          </aside>
        </div>
      ) : null}
    </>
  );
}

export function AppShell({
  children,
  title,
  subtitle,
  badges,
  masthead,
}: {
  children: ReactNode;
  title: string;
  subtitle?: string;
  /** Counts beside a nav item, so a growing queue is visible from the rail. */
  badges?: Record<string, number>;
  /** The one figure this screen is about, carried in the masthead. */
  masthead?: ReactNode;
}) {
  const { t } = useTranslation();
  const { state } = useAuth();
  const session = state.status === 'authenticated' ? state.session : null;
  const groups = visibleNav(session);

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

        <NavList groups={groups} badges={badges} />

        <div className="p-3">
          <AccountBlock />
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* The masthead carries the rail's navy across the top, so the page
            has one anchor instead of a floating white header. */}
        <header className="flex min-h-16 shrink-0 items-center gap-4 bg-navy-950 px-5 py-3">
          <MobileMenu groups={groups} badges={badges} />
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
