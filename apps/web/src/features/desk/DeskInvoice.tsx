import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { FileText, TriangleAlert } from 'lucide-react';
import { Link } from 'react-router-dom';

import { isoDate } from '../../lib/format';
import { ApiError, api } from '../../lib/api/client';
import { Button } from '../../components/ui/primitives';
import { useSession } from '../auth/AuthProvider';
import { can } from '../auth/session';
import { deskErrorMessage } from './desk-errors';
import type { DeskOrder } from './desk-data';

export type ApiDeskInvoice = {
  id: string;
  invoice_number: string;
  status: string;
  issue_date: string | null;
};

/**
 * The facture, once the order has reached the pharmacy: make the draft,
 * then issue it. Issuing is refused while the pharmacy's NIF or RC is
 * missing, and the refusal leads straight to the pharmacy to add them.
 *
 * No tax is added. The server keeps grand total equal to subtotal until the
 * accountant says which TVA rules apply; the line under the buttons says so.
 */
export function DeskInvoice({
  order,
  invoice,
}: {
  order: DeskOrder;
  invoice: ApiDeskInvoice | null;
}) {
  const { t } = useTranslation();
  const session = useSession();
  const queryClient = useQueryClient();
  const manage = can(session, 'invoices.manage');
  const [failure, setFailure] = useState<{ text: string; idsMissing: boolean } | null>(null);

  const act = useMutation({
    mutationFn: () =>
      invoice
        ? api.post(`/api/v1/invoices/${invoice.id}/issue`)
        : api.post(`/api/v1/orders/${order.id}/invoice`, {}),
    onSuccess: async () => {
      setFailure(null);
      await queryClient.invalidateQueries({ queryKey: ['desk-invoice', order.id] });
    },
    onError: (error) =>
      setFailure({
        text: deskErrorMessage(error, t),
        idsMissing: error instanceof ApiError && error.code === 'invoice_buyer_ids_missing',
      }),
  });

  if (!invoice && (order.status !== 'delivered' || !manage)) return null;
  const draft = invoice?.status === 'draft';

  return (
    <div data-testid="desk-invoice" className="mt-4 border-t border-ink-200 pt-3">
      <h3 className="flex items-center gap-1.5 text-xs font-semibold text-ink-900">
        <FileText className="size-3.5" aria-hidden />
        {t('print.invoice')}
      </h3>
      <p className="mt-1 text-xs text-ink-600">
        {invoice === null ? (
          t('desk.invoice_none')
        ) : draft ? (
          t('desk.invoice_draft', { number: invoice.invoice_number })
        ) : (
          <>
            {t('desk.invoice_state', {
              number: invoice.invoice_number,
              status: t(`desk.invoice_status_${invoice.status}`, { defaultValue: invoice.status }),
            })}
            {invoice.issue_date ? ` · ${isoDate(invoice.issue_date)}` : null}
          </>
        )}
      </p>
      {manage && (invoice === null || draft) ? (
        <>
          <Button
            type="button"
            size="sm"
            className="mt-2"
            loading={act.isPending}
            onClick={() => act.mutate()}
          >
            {t(invoice === null ? 'desk.invoice_create' : 'desk.invoice_issue')}
          </Button>
          <p className="mt-2 text-[0.6875rem] text-ink-500">{t('desk.invoice_no_tax')}</p>
        </>
      ) : null}
      {failure ? (
        <p
          role="alert"
          dir="auto"
          className="mt-2 flex items-start gap-2 rounded-lg bg-danger-100 px-3 py-2 text-[0.6875rem] text-danger-700"
        >
          <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
          <span>
            {failure.text}
            {failure.idsMissing ? (
              <>
                {' '}
                <Link to={`/pharmacies/${order.pharmacyId}`} className="font-semibold underline">
                  {t('desk.open_pharmacy')}
                </Link>
              </>
            ) : null}
          </span>
        </p>
      ) : null}
    </div>
  );
}
