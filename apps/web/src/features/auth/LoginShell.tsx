import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Globe } from 'lucide-react';
import { useState } from 'react';

import { cn } from '../../lib/cn';
import { LANGUAGES, type Language, applyLanguage } from '../../lib/i18n';

/**
 * The door to the depot.
 *
 * The navy carries across the whole inline-start panel — the same navy as the
 * rail and masthead behind it — so signing in reads as stepping into a building
 * already visible rather than passing through an unrelated gate. The form side
 * stays on the board grey the work surface uses.
 *
 * What the navy panel says is the product's one claim, in the depot's own
 * terms: stock reaches a pharmacy only after three gates. It is numbered
 * because it genuinely is a sequence, and it is the rule the software actually
 * enforces rather than a slogan about it.
 */

/**
 * The capsule, tilted.
 *
 * Drawn flat it reads as a toggle switch — a coloured track with a knob at one
 * end — which is the wrong object entirely. Off the horizontal it reads as
 * what it is. The tilt is fixed rather than mirrored under RTL: a capsule is
 * an object, not a direction.
 */
function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn('size-9 shrink-0', className)} aria-hidden>
      <g transform="rotate(-35 16 16)">
        <rect x="2" y="11" width="28" height="10" rx="5" fill="#0c5bd6" />
        <path d="M16 11h9a5 5 0 0 1 0 10h-9z" fill="#22c55e" />
        <path d="M16 11v10" stroke="#04142c" strokeOpacity=".35" strokeWidth="1" />
      </g>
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
        className="flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium text-ink-600 ring-1 ring-ink-300 hover:bg-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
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

const GATES = [
  { name: 'auth.gate_1', note: 'auth.gate_1_note' },
  { name: 'auth.gate_2', note: 'auth.gate_2_note' },
  { name: 'auth.gate_3', note: 'auth.gate_3_note' },
] as const;

export function LoginShell({ children }: { children: ReactNode }) {
  const { t } = useTranslation();

  return (
    <div className="flex min-h-screen flex-col bg-board lg:flex-row">
      {/* Two real columns. At 26rem against a 1440px window the form was adrift
          in an empty field; the panel now holds its share of the page. */}
      <aside className="flex shrink-0 flex-col bg-navy-950 px-6 py-6 lg:w-[42%] lg:max-w-[34rem] lg:min-w-[24rem] lg:px-12 lg:py-10">
        <div className="flex items-center gap-3">
          <BrandMark />
          <p className="text-[1.0625rem] font-semibold tracking-tight text-white">
            {t('app.name')}
          </p>
        </div>

        {/* Hidden on narrow screens: a phone sign-in should be the form, not
            an argument for the product. The block is centred in what is left
            after the brand, so the claim and its three gates stay one unit
            instead of being flung to opposite ends of a tall window. */}
        <div className="hidden lg:flex lg:flex-1 lg:flex-col lg:justify-center lg:pb-10">
          <p className="max-w-[20rem] text-xl leading-snug font-medium text-balance text-white">
            {t('auth.gates_lead')}
          </p>
          <ol className="mt-8 max-w-[22rem] space-y-5">
            {GATES.map((gate, index) => (
              <li key={gate.name} className="flex gap-3.5">
                <span className="code mt-px grid size-6 shrink-0 place-items-center rounded border border-white/20 text-[0.6875rem] text-white/70 tabular-nums">
                  <bdi>{index + 1}</bdi>
                </span>
                <span className="min-w-0">
                  <span className="block text-sm font-medium text-white">{t(gate.name)}</span>
                  <span className="mt-0.5 block text-[0.8125rem] leading-relaxed text-white/45">
                    {t(gate.note)}
                  </span>
                </span>
              </li>
            ))}
          </ol>
          <p className="mt-9 max-w-[22rem] border-t border-white/10 pt-4 text-xs leading-relaxed text-white/35">
            {t('auth.footnote')}
          </p>
        </div>
      </aside>

      <main className="flex flex-1 flex-col">
        <div className="flex justify-end px-6 py-5">
          <LanguagePicker />
        </div>
        {/* Nudged above true centre: an optically centred form sits a little
            high, and this one has a link hanging below it. */}
        <div className="flex flex-1 justify-center px-6 pb-14 lg:items-center lg:pb-28">
          <div className="w-full max-w-[23rem]">{children}</div>
        </div>
      </main>
    </div>
  );
}
