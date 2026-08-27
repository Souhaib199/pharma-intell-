import { AlertCircle, CheckCircle2, Info, LoaderCircle, X } from "lucide-react";
import type { ReactNode } from "react";

import { useDirtyForm } from "../../app/navigation/UnsavedChangesProvider";

export function LoadingBlock({ label = "Loading" }: { label?: string }) {
  return <div className="loadingBlock" role="status"><LoaderCircle className="spin" size={20} /><span>{label}</span></div>;
}

export function PageLoader() { return <main className="pageLoader"><LoadingBlock label="Restoring your session" /></main>; }

export function EmptyState({ title, message, action }: { title: string; message: string; action?: ReactNode }) {
  return <div className="emptyState"><Info size={22} /><div><h3>{title}</h3><p>{message}</p>{action}</div></div>;
}

export function InlineError({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div className="inlineError" role="alert"><AlertCircle size={19} /><span>{message}</span>{onRetry ? <button className="textButton" onClick={onRetry}>Retry</button> : null}</div>;
}

export function StatusBadge({ status }: { status: string }) {
  return <span className={`statusBadge status-${status}`}>{status}</span>;
}

export function Modal({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const { confirmDiscard } = useDirtyForm(false);
  const close = () => { if (confirmDiscard()) onClose(); };
  return <div className="modalBackdrop" role="presentation" onMouseDown={(event) => { if (event.currentTarget === event.target) close(); }}>
    <section className="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      <div className="modalHeader"><h2 id="modal-title">{title}</h2><button className="iconButton" aria-label="Close dialog" onClick={close}><X size={18} /></button></div>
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
  return <Modal title="Delete record" onClose={onClose}>
    <div className="deleteConfirm">
      <p className="modalIntro">Delete <strong>{recordName}</strong>?</p>
      <p>This permanently removes this record. This action cannot be undone.</p>
      <div className="formActions"><button type="button" className="secondaryButton" onClick={onClose} disabled={busy}>Keep record</button><button type="button" className="dangerButton" onClick={onConfirm} disabled={busy}>{busy ? "Deleting..." : "Delete permanently"}</button></div>
    </div>
  </Modal>;
}

export function Toast({ kind, message, onDismiss }: { kind: "success" | "error"; message: string; onDismiss: () => void }) {
  return <div className={`toast toast-${kind}`} role="status">{kind === "success" ? <CheckCircle2 size={18} /> : <AlertCircle size={18} />}<span>{message}</span><button className="iconButton" aria-label="Dismiss notification" onClick={onDismiss}><X size={16} /></button></div>;
}
