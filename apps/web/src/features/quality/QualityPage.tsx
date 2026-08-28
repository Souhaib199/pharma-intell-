import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ClipboardCheck, FlaskConical, Search, ShieldCheck } from "lucide-react";

import {
  completeQualityInspection,
  createQualityInspection,
  getQualityBatch,
  getQualityBatches,
  getQualitySummary,
  rejectQualityBatch,
  releaseQualityBatch,
  startQualityReview,
} from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock, Modal, StatusBadge } from "../../components/ui/Feedback";
import type { BatchQualityStatus, InspectionStatus, QualityBatch, QualityBatchDetail, QualityInspection, QualitySummary } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

const tabs: Array<[BatchQualityStatus | "", string]> = [
  ["", "All batches"],
  ["quarantined", "Quarantined"],
  ["under_review", "Under review"],
  ["released", "Released"],
  ["rejected", "Rejected"],
];

const errorMessage = (cause: unknown) => cause instanceof ApiClientError ? cause.message : "Quality data could not be loaded.";

export function QualityPage() {
  const { hasPermission } = useAuth();
  const canRead = hasPermission("quality.read");
  const canManage = hasPermission("quality.manage");
  const canRelease = hasPermission("quality.release");
  const [summary, setSummary] = useState<QualitySummary | null>(null);
  const [items, setItems] = useState<QualityBatch[]>([]);
  const [selected, setSelected] = useState<QualityBatchDetail | null>(null);
  const [status, setStatus] = useState<BatchQualityStatus | "">("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [inspectionMode, setInspectionMode] = useState<"create" | "complete" | null>(null);

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const [nextSummary, nextBatches] = await Promise.all([
        getQualitySummary(),
        getQualityBatches(1, 100, { quality_status: status, search }),
      ]);
      setSummary(nextSummary);
      setItems(nextBatches.items);
      if (selected) setSelected(await getQualityBatch(selected.id));
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { if (canRead) void load(); }, [canRead, status, search]);

  const selectBatch = async (batch: QualityBatch) => {
    try {
      setError("");
      setSelected(await getQualityBatch(batch.id));
    } catch (cause) {
      setError(errorMessage(cause));
    }
  };

  const mutateBatch = async (operation: () => Promise<QualityBatchDetail>) => {
    setBusy(true);
    try {
      setSelected(await operation());
      await load();
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  };

  if (!canRead) return <PageFrame title="Quality control" subtitle="Review and release pharmaceutical lots safely." sectionLabel="Quality"><EmptyState title="Access restricted" message="You do not have permission to view quality control." /></PageFrame>;

  return <PageFrame title="Quality control" subtitle="Quarantine-first receiving with deliberate inspection and lot release." sectionLabel="Quality">
    {error ? <InlineError message={error} onRetry={() => void load()} /> : null}
    <section className="qualitySummaryGrid">
      <SummaryCard label="Quarantined" value={summary?.quarantined ?? "—"} tone="quarantined" />
      <SummaryCard label="Under review" value={summary?.under_review ?? "—"} tone="under_review" />
      <SummaryCard label="Released" value={summary?.released ?? "—"} tone="released" />
      <SummaryCard label="Rejected" value={summary?.rejected ?? "—"} tone="rejected" />
    </section>
    {summary && !summary.storage_configured ? <div className="qualityNotice"><ShieldCheck size={18} /><span>Certificate upload is disabled because durable production document storage is not configured. Inspection and release workflows remain available.</span></div> : null}
    <div className="qualityToolbar toolbar">
      <div className="toolbarIntro"><FlaskConical size={17} /><strong>{items.length} visible batches</strong></div>
      <div className="searchWrap"><Search size={17} /><input aria-label="Search quality batches" placeholder="Search product or batch" value={search} onChange={(event) => setSearch(event.target.value)} /></div>
    </div>
    <div className="qualityTabs" role="tablist" aria-label="Quality batch status">
      {tabs.map(([value, label]) => <button key={value || "all"} className={status === value ? "qualityTab qualityTabActive" : "qualityTab"} onClick={() => setStatus(value)} role="tab" aria-selected={status === value}>{label}</button>)}
    </div>
    <section className="qualityLayout">
      <section className="panel tablePanel qualityPanel">
        {loading ? <LoadingBlock label="Loading quality queue" /> : items.length === 0 ? <EmptyState title="No batches in this queue" message="New receipts will appear here in quarantine." /> : <div className="qualityQueue">{items.map((batch) => <button type="button" className={`qualityQueueRow ${selected?.id === batch.id ? "qualityQueueRowActive" : ""}`} key={batch.id} onClick={() => void selectBatch(batch)}><span className="qualityQueueMain"><strong>{batch.product_name}</strong><small>{batch.product_code} · lot {batch.batch_number}</small></span><span className="qualityQueueMeta"><strong>{batch.quantity} units</strong><small>Expires {batch.expiry_date}</small></span><StatusBadge status={batch.quality_status} /></button>)}</div>}
      </section>
      <QualityDetail detail={selected} canManage={canManage} canRelease={canRelease} busy={busy} onStart={() => selected && void mutateBatch(() => startQualityReview(selected.id))} onRelease={() => selected && window.confirm("Release this batch for sale?") && void mutateBatch(() => releaseQualityBatch(selected.id))} onReject={() => selected && window.confirm("Reject this batch? Physical stock will remain traceable but unavailable for sale.") && void mutateBatch(() => rejectQualityBatch(selected.id))} onCreateInspection={() => setInspectionMode("create")} onCompleteInspection={() => setInspectionMode("complete")} />
    </section>
    {inspectionMode && selected ? <InspectionModal mode={inspectionMode} batch={selected} onClose={() => setInspectionMode(null)} onSaved={() => { setInspectionMode(null); void load(); }} /> : null}
  </PageFrame>;
}

function SummaryCard({ label, value, tone }: { label: string; value: number | string; tone: string }) {
  return <div className="qualitySummaryCard"><span className={`qualitySummaryDot qualityDot-${tone}`} /><div><span>{label}</span><strong>{value}</strong></div></div>;
}

function QualityDetail({ detail, canManage, canRelease, busy, onStart, onRelease, onReject, onCreateInspection, onCompleteInspection }: { detail: QualityBatchDetail | null; canManage: boolean; canRelease: boolean; busy: boolean; onStart: () => void; onRelease: () => void; onReject: () => void; onCreateInspection: () => void; onCompleteInspection: () => void }) {
  if (!detail) return <aside className="panel qualityDetail"><EmptyState title="Select a batch" message="Choose a lot to inspect its quality history and lifecycle actions." /></aside>;
  const pending = detail.inspections.find((inspection) => inspection.status === "pending");
  return <aside className="panel qualityDetail"><div className="qualityDetailHeader"><div><p className="eyebrow">Quality record</p><h2>{detail.batch_number}</h2><p>{detail.product_name} · {detail.product_code}</p></div><StatusBadge status={detail.quality_status} /></div><div className="qualityFacts"><div><span>Physical stock</span><strong>{detail.quantity} units</strong></div><div><span>Expiry</span><strong>{detail.expiry_date}</strong></div><div><span>Inspection state</span><strong>{detail.inspection_status.replaceAll("_", " ")}</strong></div></div><div className="qualityActions">{canManage && detail.quality_status === "quarantined" ? <button className="primaryButton" onClick={onStart} disabled={busy}><ClipboardCheck size={16} />Start review</button> : null}{canManage && detail.quality_status === "under_review" ? <button className="secondaryButton" onClick={onCreateInspection} disabled={busy}><FlaskConical size={16} />Add inspection</button> : null}{canManage && pending ? <button className="secondaryButton" onClick={onCompleteInspection} disabled={busy}>Complete pending test</button> : null}{canRelease && detail.quality_status === "under_review" ? <><button className="primaryButton" onClick={onRelease} disabled={busy}>Release for sale</button><button className="dangerButton" onClick={onReject} disabled={busy}>Reject batch</button></> : null}</div><div className="qualityHistory"><div className="sectionHeader"><div><p className="eyebrow">Inspection history</p><h3>{detail.inspections.length} test{detail.inspections.length === 1 ? "" : "s"}</h3></div></div>{detail.inspections.length ? detail.inspections.map((inspection) => <InspectionRow key={inspection.id} inspection={inspection} />) : <p className="qualityMuted">No inspection recorded yet.</p>}</div><div className="qualityHistory"><div className="sectionHeader"><div><p className="eyebrow">Certificates</p><h3>{detail.certificates.length} certificate{detail.certificates.length === 1 ? "" : "s"}</h3></div></div><p className="qualityMuted">Metadata and files will be linked here when durable document storage is configured.</p></div></aside>;
}

function InspectionRow({ inspection }: { inspection: QualityInspection }) {
  return <div className="qualityInspectionRow"><div><strong>{inspection.test_type}</strong><small>{inspection.test_date}{inspection.laboratory_reference ? ` · ${inspection.laboratory_reference}` : ""}</small></div><StatusBadge status={inspection.status} /></div>;
}

function InspectionModal({ mode, batch, onClose, onSaved }: { mode: "create" | "complete"; batch: QualityBatchDetail; onClose: () => void; onSaved: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [testType, setTestType] = useState("");
  const [reference, setReference] = useState("");
  const [testDate, setTestDate] = useState(new Date().toISOString().slice(0, 10));
  const [result, setResult] = useState("");
  const [resultStatus, setResultStatus] = useState<InspectionStatus>("passed");
  const pending = batch.inspections.find((inspection) => inspection.status === "pending");
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "create") await createQualityInspection(batch.id, { test_type: testType, laboratory_reference: reference || undefined, test_date: testDate });
      else if (pending) await completeQualityInspection(pending.id, { status: resultStatus, result_summary: result || undefined });
      onSaved();
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  };
  return <Modal title={mode === "create" ? "Add quality inspection" : "Complete inspection"} onClose={onClose}><form className="modalForm" onSubmit={submit}>{error ? <p className="formError formFull">{error}</p> : null}{mode === "create" ? <><label className="formField formFull"><span className="fieldLabel">Test type</span><input className="textInput" required value={testType} onChange={(event) => setTestType(event.target.value)} placeholder="Identity, purity, packaging" /></label><label className="formField"><span className="fieldLabel">Test date</span><input className="textInput" type="date" required value={testDate} onChange={(event) => setTestDate(event.target.value)} /></label><label className="formField"><span className="fieldLabel">Laboratory reference</span><input className="textInput" value={reference} onChange={(event) => setReference(event.target.value)} /></label></> : <><label className="formField"><span className="fieldLabel">Result</span><select className="selectInput" value={resultStatus} onChange={(event) => setResultStatus(event.target.value as InspectionStatus)}><option value="passed">Passed</option><option value="failed">Failed</option></select></label><label className="formField formFull"><span className="fieldLabel">Result summary</span><textarea className="textInput textArea" required={resultStatus === "failed"} value={result} onChange={(event) => setResult(event.target.value)} placeholder="Record the reviewed result" /></label></>}<div className="formActions formFull"><button type="button" className="secondaryButton" onClick={onClose} disabled={busy}>Cancel</button><button type="submit" className="primaryButton" disabled={busy}>{busy ? "Saving..." : mode === "create" ? "Record inspection" : "Complete inspection"}</button></div></form></Modal>;
}
