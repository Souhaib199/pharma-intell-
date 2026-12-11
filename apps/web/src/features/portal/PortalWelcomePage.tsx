import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router-dom';
import { Phone } from 'lucide-react';

import { api } from '../../lib/api/client';
import { LoginShell } from '../auth/LoginShell';

type DepotContact = { name: string; phone: string | null };

const CAN = ['welcome.can_1', 'welcome.can_2', 'welcome.can_3'] as const;

/**
 * The portal's front door, for a pharmacist who cannot sign in yet.
 *
 * A link from the depot used to land on a bare password box: no word on
 * what this is, how to get an account, or whom to call when it will not
 * let you in. This page answers those three and nothing more. It is one
 * page, not a marketing site.
 *
 * The number comes from the depot that sent the link, because two depots
 * share this system: `/portal/welcome/<depot>` reads that depot's own
 * record. Where there is no depot in the link, or the depot has not
 * recorded a number, the page says to call the depot that sent the link.
 * It never shows a number it does not have.
 */
export function PortalWelcomePage() {
  const { t } = useTranslation();
  const { depot } = useParams<{ depot?: string }>();

  const contact = useQuery({
    queryKey: ['portal', 'depot', depot],
    enabled: Boolean(depot),
    retry: false,
    // An unknown depot is a 404, and the page then reads exactly as it does
    // with no depot in the link: call whoever sent it.
    queryFn: () =>
      api
        .getAt<DepotContact>(`/api/v1/portal/depots/${encodeURIComponent(depot!)}`)
        .catch(() => null),
  });

  const known = contact.data ?? null;
  const phone = known?.phone ?? null;

  return (
    <LoginShell>
      <p className="text-[0.8125rem] font-medium text-brand-700">
        {known ? <bdi>{known.name}</bdi> : t('welcome.eyebrow')}
      </p>
      <h1 className="mt-1 text-xl font-semibold tracking-tight text-balance text-ink-900">
        {t('welcome.title')}
      </h1>
      <p className="mt-2 text-sm leading-relaxed text-ink-600">{t('welcome.lead')}</p>

      <h2 className="mt-7 text-[0.8125rem] font-semibold text-ink-900">
        {t('welcome.can_heading')}
      </h2>
      <ul className="mt-2 space-y-2">
        {CAN.map((key) => (
          <li key={key} className="flex gap-2.5 text-sm leading-relaxed text-ink-700">
            <span aria-hidden className="mt-2 size-1.5 shrink-0 rounded-full bg-brand-600" />
            <span>{t(key)}</span>
          </li>
        ))}
      </ul>

      <h2 className="mt-7 text-[0.8125rem] font-semibold text-ink-900">
        {t('welcome.account_heading')}
      </h2>
      <p className="mt-1.5 text-sm leading-relaxed text-ink-700">{t('welcome.account_body')}</p>

      <div className="mt-4 rounded-lg bg-white px-4 py-3 ring-1 ring-ink-200">
        {phone ? (
          <a
            href={`tel:${phone.replace(/[^\d+]/g, '')}`}
            className="flex items-center gap-3 text-ink-900 hover:text-brand-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
          >
            <span className="grid size-9 shrink-0 place-items-center rounded-full bg-brand-50 text-brand-700">
              <Phone className="size-4" aria-hidden />
            </span>
            <span className="min-w-0">
              <span className="block text-[0.8125rem] text-ink-500">
                {t('welcome.call', { depot: known?.name ?? '' })}
              </span>
              <span dir="ltr" className="code block text-base font-medium tabular-nums">
                {phone}
              </span>
            </span>
          </a>
        ) : (
          <p className="flex items-start gap-3 text-sm leading-relaxed text-ink-700">
            <span className="grid size-9 shrink-0 place-items-center rounded-full bg-ink-100 text-ink-500">
              <Phone className="size-4" aria-hidden />
            </span>
            <span className="pt-1.5">{t('welcome.no_number')}</span>
          </p>
        )}
      </div>

      <Link
        to="/portal/login"
        className="mt-7 flex h-10 w-full items-center justify-center rounded-lg bg-brand-600 text-sm font-medium text-white hover:bg-brand-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
      >
        {t('welcome.sign_in')}
      </Link>

      <p className="mt-8 border-t border-ink-200 pt-5 text-[0.8125rem] text-ink-500">
        {t('auth.staff_prompt')}{' '}
        <Link
          to="/login"
          className="font-medium text-brand-700 underline decoration-brand-300 underline-offset-2 hover:decoration-brand-600"
        >
          {t('auth.staff_link')}
        </Link>
      </p>
    </LoginShell>
  );
}
