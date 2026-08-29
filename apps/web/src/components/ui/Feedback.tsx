import { AlertCircle, CheckCircle2, Info, LoaderCircle, X } from "lucide-react";
import type { ReactNode } from "react";

import { useDirtyForm } from "../../app/navigation/UnsavedChangesProvider";
import { translateStatus, useI18n } from "../../lib/i18n";

export function LoadingBlock({ label = "Loading" }: { label?: string }) {
  const { t } = useI18n();
  return <div className="loadingBlock" role="status" aria-live="polite"><LoaderCircle className="spin" size={20} /><span>{t(label)}</span></div>;
}

export function PageLoader() { return <main className="pageLoader"><LoadingBlock label="Restoring your session" /></main>; }

export function EmptyState({ title, message, action }: { title: string; message: string; action?: ReactNode }) {
  const { t } = useI18n();
  return <div className="emptyState"><Info size={22} aria-hidden="true" /><div><h3>{t(title)}</h3><p>{t(message)}</p>{action}</div></div>;
}

export function InlineError({ message, onRetry }: { message: string; onRetry?: () => void }) {
  const { t } = useI18n();
  return <div className="inlineError" role="alert" aria-live="assertive"><AlertCircle size={19} aria-hidden="true" /><span>{t(message)}</span>{onRetry ? <button type="button" className="textButton" onClick={onRetry}>{t("Retry")}</button> : null}</div>;
}

export function StatusBadge({ status }: { status: string }) {
  const { t } = useI18n();
  return <span className={`statusBadge status-${status}`}>{translateStatus(status, t)}</span>;
}

export function Modal({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const { t } = useI18n();
  const { confirmDiscard } = useDirtyForm(false);
  const close = () => { if (confirmDiscard()) onClose(); };
  return <div className="modalBackdrop" role="presentation" onMouseDown={(event) => { if (event.currentTarget === event.target) close(); }}>
    <section className="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      <div className="modalHeader"><h2 id="modal-title">{t(title)}</h2><button className="iconButton" aria-label={t("Close dialog")} onClick={close}><X size={18} /></button></div>
      {children}
    </section>
  </div>;
}

export function ConfirmDeleteModal({
  recordName,
  onClose,
  onConfirm,
  busy = false,
}: {
  recordName: string;
  onClose: () => void;
  onConfirm: () => void;
  busy?: boolean;
}) {
  const { t } = useI18n();
  return <Modal title="Delete record" onClose={onClose}>
    <div className="deleteConfirm">
      <p className="modalIntro">{t("Delete")} <strong>{recordName}</strong>?</p>
      <p>{t("This permanently removes this record. This action cannot be undone.")}</p>
      <div className="formActions"><button type="button" className="secondaryButton" onClick={onClose} disabled={busy}>{t("Keep record")}</button><button type="button" className="dangerButton" onClick={onConfirm} disabled={busy}>{busy ? t("Deleting...") : t("Delete permanently")}</button></div>
    </div>
  </Modal>;
}

export function Toast({ kind, message, onDismiss }: { kind: "success" | "error"; message: string; onDismiss: () => void }) {
  const { t } = useI18n();
  return <div className={`toast toast-${kind}`} role="status" aria-live="polite">{kind === "success" ? <CheckCircle2 size={18} aria-hidden="true" /> : <AlertCircle size={18} aria-hidden="true" />}<span>{t(message)}</span><button type="button" className="iconButton" aria-label={t("Dismiss notification")} onClick={onDismiss}><X size={16} /></button></div>;
}
