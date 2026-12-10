/** The chrome that gets you to the printer, and never onto the paper.
 *
 * It carries the one thing the page cannot: what the document is required
 * to show and cannot, because nobody has typed it in yet. Better the
 * person at the printer finds out than the customer's accountant.
 */

import { Printer } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { mentionNames } from './documents';

export function PrintBar({
  title,
  missing,
  children,
}: {
  title: string;
  missing: string[];
  children?: React.ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <>
      <div className="print-bar">
        <span className="font-semibold">{title}</span>
        {children}
        <button
          type="button"
          onClick={() => window.print()}
          className="ms-auto inline-flex items-center gap-2 rounded-md bg-white px-3 py-1.5 text-sm font-semibold text-navy-900 hover:bg-ink-100"
        >
          <Printer size={16} aria-hidden="true" />
          {t('print.action')}
        </button>
      </div>
      {missing.length > 0 ? (
        <p className="print-warning">
          <strong>{t('print.missing_title')}</strong> {t('print.missing_body')}{' '}
          {mentionNames(missing).join(' ; ')}.
        </p>
      ) : null}
    </>
  );
}

export function PrintState({ children }: { children: React.ReactNode }) {
  return <p className="print-warning">{children}</p>;
}
