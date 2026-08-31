import { useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, ArrowLeft, CheckCircle2, ClipboardList, Eye, LockKeyhole, Plus, RefreshCw, ShieldAlert } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";

import {
  acknowledgeInstitutionRecall,
  acknowledgePortalRecall,
  acknowledgeRecallRecipient,
  activateRecall,
  closeRecall,
  createRecallCase,
  getBatchTrace,
  getInstitutionRecalls,
  getPortalRecalls,
  getRecallCase,
  getRecallCases,
  linkRecallFinance,
  receiveRecallReturn,
  reviewRecall,
  scopeRecallBatch,
} from "../../api/recalls";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import { formatDate } from "../../lib/format";
import { useI18n } from "../../lib/i18n";
import type { BatchTrace, RecallCase, RecallRecipient } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

const errorMessage = (cause: unknown) => cause instanceof ApiClientError ? cause.message : "The recall operation could not be completed.";
const dateTime = (value: string) => new Date(value).toISOString().slice(0, 16);

export function RecallListPage() {
  const { hasPermission } = useAuth();
  const { t } = useI18n();
  const navigate = useNavigate();
  const [data, setData] = useState<{ items: RecallCase[]; total: number } | null>(null);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const canRead = hasPermission("quality.recall.read");
  const load = () => getRecallCases().then(setData).catch((cause) => setError(errorMessage(cause)));
  useEffect(() => { if (canRead) void load(); }, [canRead]);
  if (!canRead) return <PageFrame title="Medicine recalls" subtitle="Trace affected lots and coordinate customer action." sectionLabel="Quality"><EmptyState title="Access restricted" message="You do not have permission to view medicine recalls." /></PageFrame>;
  return <PageFrame title="Medicine recalls" subtitle="Trace affected lots and coordinate customer action." sectionLabel="Quality">
    <div className="recallPageHeader"><div className="recallHeaderSignal"><ShieldAlert size={20} /><span>{data?.total ?? "--"} {t("recall cases")}</span></div><button className="primaryButton" type="button" onClick={() => setShowCreate((value) => !value)}><Plus size={16} />{t("Create recall")}</button></div>
    {error ? <InlineError message={error} onRetry={() => { setError(""); void load(); }} /> : null}
    {showCreate ? <RecallCreateForm onCreated={(record) => navigate(`/app/quality/recalls/${record.id}`)} onCancel={() => setShowCreate(false)} /> : null}
    {!data ? <LoadingBlock label="Loading recall cases" /> : data.items.length ? <section className="panel recallCaseList">{data.items.map((item) => <Link className="recallCaseRow" to={`/app/quality/recalls/${item.id}`} key={item.id}><span className="recallCaseMain"><strong>{item.reference}</strong><small>{item.source_authority} · {item.batches.length} {t("affected lots")}</small></span><span className="recallCaseMetric"><strong>{item.affected_customers}</strong><small>{t("customers")}</small></span><span className="recallCaseMetric"><strong>{item.units_reported_remaining}</strong><small>{t("units reported")}</small></span><StatusBadge status={item.status} /></Link>)}</section> : <EmptyState title="No recall cases" message="Create a case when an affected medicine notice is received." />}
  </PageFrame>;
}

function RecallCreateForm({ onCreated, onCancel }: { onCreated: (record: RecallCase) => void; onCancel: () => void }) {
  const [form, setForm] = useState({ reference: "", source_authority: "", official_reference: "", notice_received_at: dateTime(new Date().toISOString()), reason: "", instructions: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async (event: FormEvent) => { event.preventDefault(); setBusy(true); setError(""); try { onCreated(await createRecallCase(form)); } catch (cause) { setError(errorMessage(cause)); } finally { setBusy(false); } };
  const update = (key: keyof typeof form, value: string) => setForm((current) => ({ ...current, [key]: value }));
  return <form className="panel recallForm" onSubmit={submit}><div className="sectionHeader"><div><p className="eyebrow">New case</p><h2>Register a medicine recall</h2></div><button className="iconButton" type="button" aria-label="Close form" onClick={onCancel}>×</button></div>{error ? <div className="formError">{error}</div> : null}<label className="formField"><span className="fieldLabel">Internal reference</span><input className="textInput" required value={form.reference} onChange={(event) => update("reference", event.target.value)} /></label><label className="formField"><span className="fieldLabel">Source authority</span><input className="textInput" required value={form.source_authority} onChange={(event) => update("source_authority", event.target.value)} /></label><label className="formField"><span className="fieldLabel">Official reference</span><input className="textInput" required value={form.official_reference} onChange={(event) => update("official_reference", event.target.value)} /></label><label className="formField"><span className="fieldLabel">Notice received</span><input className="textInput" type="datetime-local" required value={form.notice_received_at} onChange={(event) => update("notice_received_at", event.target.value)} /></label><label className="formField formFull"><span className="fieldLabel">Reason</span><textarea className="textInput textArea" required value={form.reason} onChange={(event) => update("reason", event.target.value)} /></label><label className="formField formFull"><span className="fieldLabel">Instructions</span><textarea className="textInput textArea" required value={form.instructions} onChange={(event) => update("instructions", event.target.value)} /></label><div className="formActions formFull"><button className="secondaryButton" type="button" onClick={onCancel}>{"Cancel"}</button><button className="primaryButton" disabled={busy}>{busy ? "Creating..." : "Create recall"}</button></div></form>;
}

export function RecallDetailPage() {
  const { caseId = "" } = useParams();
  const { hasPermission } = useAuth();
  const [record, setRecord] = useState<RecallCase | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [batchId, setBatchId] = useState("");
  const [trace, setTrace] = useState<BatchTrace | null>(null);
  const [returnRecipient, setReturnRecipient] = useState("");
  const [returnQuantity, setReturnQuantity] = useState("1");
  const [quarantineLocation, setQuarantineLocation] = useState("");
  const [financeAmount, setFinanceAmount] = useState("0");
  const [financeCurrency, setFinanceCurrency] = useState("DZD");
  const load = async () => { try { setError(""); setRecord(await getRecallCase(caseId)); } catch (cause) { setError(errorMessage(cause)); } };
  useEffect(() => { if (hasPermission("quality.recall.read")) void load(); }, [caseId, hasPermission]);
  const mutate = async (operation: () => Promise<RecallCase>) => { setBusy(true); setError(""); try { setRecord(await operation()); } catch (cause) { setError(errorMessage(cause)); } finally { setBusy(false); } };
  if (!hasPermission("quality.recall.read")) return <PageFrame title="Medicine recall" subtitle="Review affected lot traceability." sectionLabel="Quality"><EmptyState title="Access restricted" message="You do not have permission to view medicine recalls." /></PageFrame>;
  if (!record) return <PageFrame title="Medicine recall" subtitle="Review affected lot traceability." sectionLabel="Quality">{error ? <InlineError message={error} onRetry={() => void load()} /> : <LoadingBlock label="Loading recall case" />}</PageFrame>;
  return <PageFrame title={record.reference} subtitle={record.reason} sectionLabel="Quality">
    <Link className="backLink" to="/app/quality/recalls"><ArrowLeft size={15} />Back to recalls</Link>{error ? <InlineError message={error} onRetry={() => void load()} /> : null}
    <section className="recallOverview"><div><p className="eyebrow">Recall state</p><div className="recallState"><StatusBadge status={record.status} /><span>{record.source_authority} · {record.official_reference}</span></div><p className="mutedText">{record.instructions}</p></div><div className="recallActions">{record.status === "draft" && hasPermission("quality.recall.review") ? <button className="secondaryButton" disabled={busy} onClick={() => void mutate(() => reviewRecall(record.id))}>Review scope</button> : null}{record.status === "under_review" && hasPermission("quality.recall.activate") ? <button className="primaryButton" disabled={busy || !record.batches.length} onClick={() => void mutate(() => activateRecall(record.id))}><LockKeyhole size={16} />Activate and block</button> : null}{(record.status === "active" || record.status === "closing") && hasPermission("quality.recall.close") ? <button className="secondaryButton" disabled={busy} onClick={() => void mutate(() => closeRecall(record.id))}>Close case</button> : null}</div></section>
    <div className="recallStats"><Metric label="Affected customers" value={record.affected_customers} /><Metric label="Units delivered" value={record.units_delivered} /><Metric label="Units remaining" value={record.units_reported_remaining} /><Metric label="Units returned" value={record.units_returned} /></div>
    {record.status === "draft" || record.status === "under_review" ? <form className="panel recallInlineForm" onSubmit={async (event) => { event.preventDefault(); if (!batchId) return; setBusy(true); try { setRecord(await scopeRecallBatch(record.id, batchId)); setBatchId(""); } catch (cause) { setError(errorMessage(cause)); } finally { setBusy(false); } }}><div><p className="eyebrow">Affected lot scope</p><h2>Add a batch</h2></div><input className="textInput" placeholder="Batch UUID" value={batchId} onChange={(event) => setBatchId(event.target.value)} /><button className="secondaryButton" disabled={busy || !batchId}><Plus size={16} />Add batch</button></form> : null}
    <section className="panel"><div className="sectionHeader"><div><p className="eyebrow">Traceability scope</p><h2>{record.batches.length} affected lots</h2></div></div>{record.batches.length ? <div className="recallBatchList">{record.batches.map((batch) => <div className="recallBatchRow" key={batch.id}><span><strong>{batch.product_name}</strong><small>{batch.product_code} · lot {batch.lot_number} · expires {formatDate(batch.expiry_date)}</small></span><span><StatusBadge status={batch.status} />{hasPermission("quality.recall.read") ? <button className="iconButton" title="View batch trace" aria-label="View batch trace" onClick={() => void getBatchTrace(batch.batch_id).then(setTrace).catch((cause) => setError(errorMessage(cause)))}><Eye size={16} /></button> : null}</span></div>)}</div> : <EmptyState title="No lots scoped" message="Add the exact affected batch before review." />}</section>
    {trace ? <section className="panel recallTrace"><div className="sectionHeader"><div><p className="eyebrow">Batch trace</p><h2>{trace.lot_number}</h2></div><button className="iconButton" aria-label="Close batch trace" onClick={() => setTrace(null)}>×</button></div><div className="recallStats"><Metric label="Physical units" value={trace.current_physical_quantity} /><Metric label="Quarantine" value={trace.current_quarantine_quantity} /><Metric label="Deliveries" value={trace.deliveries.length} /><Metric label="Allocated orders" value={trace.allocated_orders.length} /></div><div className="recallTraceRows">{trace.customers.map((customer, index) => <div key={index}><span>{String(customer.customer_name)}</span><strong>{String(customer.quantity_delivered)} units delivered</strong></div>)}</div></section> : null}
    <section className="panel"><div className="sectionHeader"><div><p className="eyebrow">Customer action</p><h2>{record.recipients.length} recipients</h2></div><ClipboardList size={18} /></div>{record.recipients.length ? <div className="recallRecipients">{record.recipients.map((recipient) => <RecipientRow key={recipient.id} record={record} recipient={recipient} onSaved={setRecord} onError={setError} />)}</div> : <EmptyState title="No delivered customers found" message="Only distributor-managed delivered fulfillment lines can be traced into recipients." />}</section>
    <div className="recallOperationsGrid"><ReturnForm caseId={record.id} recipientId={returnRecipient} quantity={returnQuantity} locationId={quarantineLocation} setRecipient={setReturnRecipient} setQuantity={setReturnQuantity} setLocation={setQuarantineLocation} onSaved={setRecord} onError={setError} /><FinanceForm caseId={record.id} amount={financeAmount} currency={financeCurrency} setAmount={setFinanceAmount} setCurrency={setFinanceCurrency} onSaved={setRecord} onError={setError} /></div>
    <section className="panel recallTimeline"><div className="sectionHeader"><div><p className="eyebrow">Operational history</p><h2>Timeline</h2></div><RefreshCw size={18} /></div>{record.timeline.length ? record.timeline.map((event) => <div className="recallTimelineRow" key={event.id}><CheckCircle2 size={16} /><span><strong>{event.event_type.replaceAll("_", " ")}</strong><small>{formatDate(event.created_at)}</small></span></div>) : <p className="mutedText">No events yet.</p>}</section>
  </PageFrame>;
}

function Metric({ label, value }: { label: string; value: number }) { return <div className="recallMetric"><span>{label}</span><strong>{value.toLocaleString()}</strong></div>; }

function RecipientRow({ record, recipient, onSaved, onError }: { record: RecallCase; recipient: RecallRecipient; onSaved: (record: RecallCase) => void; onError: (message: string) => void }) {
  const [remaining, setRemaining] = useState(String(recipient.reported_remaining ?? ""));
  const [busy, setBusy] = useState(false);
  const acknowledge = async () => { if (remaining === "") return; setBusy(true); try { await acknowledgeRecallRecipient(record.id, recipient.id, Number(remaining)); onSaved(await getRecallCase(record.id)); } catch (cause) { onError(errorMessage(cause)); } finally { setBusy(false); } };
  return <div className="recallRecipientRow"><span><strong>{recipient.customer_name}</strong><small>{recipient.customer_type} · lot {recipient.lot_number} · {recipient.quantity_delivered} delivered</small></span><StatusBadge status={recipient.acknowledgement_status} />{recipient.acknowledgement_status === "pending" ? <div className="recallAckControl"><input className="textInput" type="number" min="0" max={recipient.quantity_delivered} placeholder="Remaining" value={remaining} onChange={(event) => setRemaining(event.target.value)} /><button className="secondaryButton" disabled={busy || remaining === ""} onClick={() => void acknowledge()}>{busy ? "Saving..." : "Acknowledge"}</button></div> : <small>{recipient.reported_remaining} remaining · {recipient.quantity_returned} returned</small>}</div>;
}

function ReturnForm({ caseId, recipientId, quantity, locationId, setRecipient, setQuantity, setLocation, onSaved, onError }: { caseId: string; recipientId: string; quantity: string; locationId: string; setRecipient: (value: string) => void; setQuantity: (value: string) => void; setLocation: (value: string) => void; onSaved: (record: RecallCase) => void; onError: (message: string) => void }) {
  const [busy, setBusy] = useState(false);
  const submit = async (event: FormEvent) => { event.preventDefault(); setBusy(true); try { onSaved(await receiveRecallReturn(caseId, { recipient_id: recipientId, quantity: Number(quantity), quarantine_location_id: locationId })); } catch (cause) { onError(errorMessage(cause)); } finally { setBusy(false); } };
  return <form className="panel recallOperationForm" onSubmit={submit}><p className="eyebrow">Returns</p><h2>Receive to quarantine</h2><input className="textInput" required placeholder="Recipient UUID" value={recipientId} onChange={(event) => setRecipient(event.target.value)} /><input className="textInput" required type="number" min="1" value={quantity} onChange={(event) => setQuantity(event.target.value)} /><input className="textInput" required placeholder="Quarantine location UUID" value={locationId} onChange={(event) => setLocation(event.target.value)} /><button className="secondaryButton" disabled={busy}><AlertTriangle size={16} />{busy ? "Recording..." : "Record quarantined return"}</button></form>;
}

function FinanceForm({ caseId, amount, currency, setAmount, setCurrency, onSaved, onError }: { caseId: string; amount: string; currency: string; setAmount: (value: string) => void; setCurrency: (value: string) => void; onSaved: (record: RecallCase) => void; onError: (message: string) => void }) {
  const [busy, setBusy] = useState(false);
  const submit = async (event: FormEvent) => { event.preventDefault(); setBusy(true); try { onSaved(await linkRecallFinance(caseId, { status: "pending_review", amount, currency_code: currency })); } catch (cause) { onError(errorMessage(cause)); } finally { setBusy(false); } };
  return <form className="panel recallOperationForm" onSubmit={submit}><p className="eyebrow">Finance</p><h2>Reconciliation link</h2><input className="textInput" required type="number" min="0" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /><input className="textInput" required maxLength={3} value={currency} onChange={(event) => setCurrency(event.target.value.toUpperCase())} /><button className="secondaryButton" disabled={busy}>{busy ? "Linking..." : "Link review"}</button></form>;
}

type CustomerRecallProps = { institutional?: boolean };
export function CustomerRecallPage({ institutional = false }: CustomerRecallProps) {
  const { t } = useI18n();
  const [cases, setCases] = useState<RecallCase[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const load = () => (institutional ? getInstitutionRecalls() : getPortalRecalls()).then(setCases).catch((cause) => setError(errorMessage(cause)));
  useEffect(() => { void load(); }, [institutional]);
  const acknowledge = async (record: RecallCase, recipient: RecallRecipient, remaining: number) => { setBusy(recipient.id); try { if (institutional) await acknowledgeInstitutionRecall(recipient.id, remaining); else await acknowledgePortalRecall(recipient.id, remaining); await load(); } catch (cause) { setError(errorMessage(cause)); } finally { setBusy(""); } };
  return <div className="customerRecallPage"><div className="portalHeading"><div><p className="eyebrow">{institutional ? t("Institutional workspace") : t("Pharmacy portal")}</p><h1>{t("Medicine recalls")}</h1><p>{t("Review affected lots and confirm the stock remaining at your location.")}</p></div><ShieldAlert size={26} /></div>{error ? <InlineError message={error} onRetry={() => { setError(""); void load(); }} /> : null}{cases === null ? <LoadingBlock label="Loading recall notices" /> : cases.length ? cases.map((record) => <section className="portalPanel customerRecallCard" key={record.id}><div className="panelHeader"><div><p className="eyebrow">{record.reference}</p><h2>{record.reason}</h2><small>{record.source_authority} · {record.instructions}</small></div><StatusBadge status={record.status} /></div>{record.recipients.map((recipient) => <CustomerRecipient key={recipient.id} recipient={recipient} busy={busy === recipient.id} onAcknowledge={(remaining) => void acknowledge(record, recipient, remaining)} />)}</section>) : <EmptyState title="No active recall notices" message="Your workspace has no affected delivered lots." />}</div>;
}

function CustomerRecipient({ recipient, busy, onAcknowledge }: { recipient: RecallRecipient; busy: boolean; onAcknowledge: (remaining: number) => void }) { const [remaining, setRemaining] = useState(String(recipient.reported_remaining ?? "")); return <div className="customerRecallRow"><span><strong>{recipient.product_name} · lot {recipient.lot_number}</strong><small>{recipient.quantity_delivered} delivered · {recipient.quantity_returned} returned</small></span>{recipient.acknowledgement_status === "pending" ? <div className="recallAckControl"><input className="textInput" type="number" min="0" max={recipient.quantity_delivered} placeholder="Remaining" value={remaining} onChange={(event) => setRemaining(event.target.value)} /><button className="primaryButton" disabled={busy || remaining === ""} onClick={() => onAcknowledge(Number(remaining))}>{busy ? "Saving..." : "Acknowledge"}</button></div> : <StatusBadge status={recipient.acknowledgement_status} />}</div>; }
