import { useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, Banknote, CheckCircle2, ClipboardCheck, PackageCheck, Truck } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { acknowledgeSupplierReturn, approveSupplierReturn, createSupplierClaim, dispatchSupplierReturn, getSupplierReturn, getSupplierReturns, getSupplierClaims, resolveSupplierClaim, reviewSupplierReturn, submitSupplierClaim } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import { formatMoney } from "../../lib/format";
import { useI18n } from "../../lib/i18n";
import type { SupplierClaim, SupplierReturn } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

const errorMessage = (cause: unknown) => cause instanceof ApiClientError ? cause.message : "The supplier quality record could not be loaded.";
const key = () => `codex-${crypto.randomUUID()}`;

export function SupplierReturnListPage() {
  const { hasPermission } = useAuth();
  const { t } = useI18n();
  const [items, setItems] = useState<SupplierReturn[] | null>(null);
  const [error, setError] = useState("");
  const load = () => { setError(""); getSupplierReturns().then((result) => setItems(result.items)).catch((cause) => setError(errorMessage(cause))); };
  useEffect(() => { if (hasPermission("quality.supplier_return.read")) load(); }, [hasPermission]);
  if (!hasPermission("quality.supplier_return.read")) return <PageFrame title="Supplier returns" subtitle="Control rejected inbound medicine before it leaves the warehouse." sectionLabel="Quality"><EmptyState title="Access restricted" message="You do not have permission to view supplier returns." /></PageFrame>;
  return <PageFrame title="Supplier returns" subtitle="Trace rejected quantities from quality decision to supplier acknowledgement." sectionLabel="Quality"><div className="qualityToolbar toolbar"><div className="toolbarIntro"><Truck size={18} /><strong>{items?.length ?? 0} {t("supplier returns")}</strong></div><Link className="quietLink" to="/app/quality/supplier-claims">{t("Supplier claims")} <ArrowRight size={15} /></Link></div>{error ? <InlineError message={error} onRetry={load} /> : items === null ? <LoadingBlock label="Loading supplier returns" /> : items.length ? <section className="panel tablePanel qualityPanel"><div className="qualityQueue">{items.map((item) => <Link className="qualityQueueRow" key={item.id} to={`/app/quality/supplier-returns/${item.id}`}><span className="qualityQueueMain"><strong>{item.reference}</strong><small>{item.lines.reduce((sum, line) => sum + line.rejected_quantity, 0)} {t("rejected units")} · {item.lines.length} {t("line")}</small></span><span className="qualityQueueMeta"><strong>{item.shipments.reduce((sum, shipment) => sum + shipment.lines.reduce((total, line) => total + line.quantity, 0), 0)} {t("returned")}</strong><small>{new Date(item.created_at).toLocaleDateString()}</small></span><StatusBadge status={item.status} /></Link>)}</div></section> : <EmptyState title="No supplier returns" message="Rejected receiving quantities will appear here after a quality disposition." />}</PageFrame>;
}

export function SupplierReturnDetailPage() {
  const { returnId } = useParams();
  const { hasPermission } = useAuth();
  const { t } = useI18n();
  const [record, setRecord] = useState<SupplierReturn | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = () => { if (!returnId) return; setError(""); getSupplierReturn(returnId).then(setRecord).catch((cause) => setError(errorMessage(cause))); };
  useEffect(() => { if (hasPermission("quality.supplier_return.read")) load(); }, [returnId, hasPermission]);
  const act = async (operation: () => Promise<SupplierReturn>) => { setBusy(true); setError(""); try { setRecord(await operation()); } catch (cause) { setError(errorMessage(cause)); } finally { setBusy(false); } };
  if (!hasPermission("quality.supplier_return.read")) return <PageFrame title="Supplier return" subtitle="Controlled quality return record." sectionLabel="Quality"><EmptyState title="Access restricted" message="You do not have permission to view supplier returns." /></PageFrame>;
  if (!record && !error) return <PageFrame title="Supplier return" subtitle="Controlled quality return record." sectionLabel="Quality"><LoadingBlock label="Loading supplier return" /></PageFrame>;
  if (!record) return <PageFrame title="Supplier return" subtitle="Controlled quality return record." sectionLabel="Quality"><InlineError message={error} onRetry={load} /></PageFrame>;
  const remaining = record.lines.reduce((sum, line) => sum + line.rejected_quantity - line.returned_quantity, 0);
  return <PageFrame title={record.reference} subtitle={`${t("Supplier return")} · ${t("supplier quality")}`} sectionLabel="Quality"><div className="detailBackRow"><Link className="backLink" to="/app/quality/supplier-returns"><ArrowLeft size={15} />{t("Back to supplier returns")}</Link><StatusBadge status={record.status} /></div>{error ? <InlineError message={error} onRetry={load} /> : null}<div className="detailGrid"><section className="panel detailPanel"><div className="detailHero"><span className="detailIcon"><ClipboardCheck size={22} /></span><div><p className="eyebrow">{t("Inbound quality record")}</p><h2>{record.reference}</h2><p>{t("Rejected quantities remain non-sellable until dispatched.")}</p></div></div><div className="detailSections"><div className="detailSection"><div className="detailSectionTitle"><PackageCheck size={17} /><h3>{t("Rejected lines")}</h3></div><div className="tableScroll"><table><thead><tr><th>{t("Product / batch")}</th><th>{t("Rejected")}</th><th>{t("Returned")}</th><th>{t("Reason")}</th><th>{t("Acquisition cost")}</th></tr></thead><tbody>{record.lines.map((line) => <tr key={line.id}><td><strong>{line.product_id.slice(0, 8)}...</strong><span className="tableSubtext">{line.batch_id.slice(0, 8)}...</span></td><td>{line.rejected_quantity}</td><td>{line.returned_quantity}</td><td><StatusBadge status={line.rejection_reason} /></td><td>{line.original_acquisition_unit_cost == null ? t("Incomplete") : formatMoney(String(line.original_acquisition_unit_cost), line.currency_code || "DZD")}</td></tr>)}</tbody></table></div></div><div className="detailSection"><div className="detailSectionTitle"><Truck size={17} /><h3>{t("Shipment history")}</h3></div>{record.shipments.length ? record.shipments.map((shipment) => <div className="relationshipRow" key={shipment.id}><div><strong>{shipment.shipment_reference}</strong><span>{shipment.lines.reduce((sum, line) => sum + line.quantity, 0)} {t("units")} · {new Date(shipment.dispatched_at).toLocaleString()}</span></div><StatusBadge status={shipment.status} /></div>) : <p className="qualityMuted">{t("No dispatch recorded yet.")}</p>}</div></div></section><aside className="panel detailAside"><p className="eyebrow">{t("Controlled actions")}</p><div className="qualityActions">{record.status === "draft" && hasPermission("quality.supplier_return.review") ? <button className="secondaryButton" disabled={busy} onClick={() => void act(() => reviewSupplierReturn(record.id))}><ClipboardCheck size={16} />{t("Review")}</button> : null}{record.status === "under_review" && hasPermission("quality.supplier_return.approve") ? <button className="primaryButton" disabled={busy} onClick={() => void act(() => approveSupplierReturn(record.id, key()))}><CheckCircle2 size={16} />{t("Approve")}</button> : null}{["approved", "ready_to_return", "dispatched"].includes(record.status) && remaining > 0 && hasPermission("quality.supplier_return.dispatch") ? <button className="primaryButton" disabled={busy} onClick={() => void act(() => dispatchSupplierReturn(record.id, { shipment_reference: `SHIP-${key().slice(-8)}`, idempotency_key: key(), lines: record.lines.filter((line) => line.rejected_quantity > line.returned_quantity).map((line) => ({ return_line_id: line.id, quantity: line.rejected_quantity - line.returned_quantity })) }))}><Truck size={16} />{t("Dispatch remaining")}</button> : null}{record.status === "dispatched" && !remaining && hasPermission("quality.supplier_return.dispatch") ? <button className="secondaryButton" disabled={busy} onClick={() => void act(() => acknowledgeSupplierReturn(record.id, key()))}><CheckCircle2 size={16} />{t("Supplier received")}</button> : null}{record.status === "supplier_received" && hasPermission("quality.supplier_claim.create") ? <button className="secondaryButton" disabled={busy} onClick={() => void act(async () => { await createSupplierClaim(record.id); return getSupplierReturn(record.id); })}><Banknote size={16} />{t("Open supplier claim")}</button> : null}</div><div className="infoRows"><div><span>{t("Receipt")}</span><strong>{record.receipt_id.slice(0, 8)}...</strong></div><div><span>{t("Purchase order")}</span><strong>{record.purchase_order_id.slice(0, 8)}...</strong></div><div><span>{t("Remaining to return")}</span><strong>{remaining}</strong></div></div></aside></div></PageFrame>;
}

export function SupplierClaimsPage() {
  const { hasPermission } = useAuth();
  const { t } = useI18n();
  const [items, setItems] = useState<SupplierClaim[] | null>(null);
  const [error, setError] = useState("");
  const load = () => { setError(""); getSupplierClaims().then((result) => setItems(result.items)).catch((cause) => setError(errorMessage(cause))); };
  useEffect(() => { if (hasPermission("quality.supplier_claim.read")) load(); }, [hasPermission]);
  if (!hasPermission("quality.supplier_claim.read")) return <PageFrame title="Supplier claims" subtitle="Reconcile supplier quality outcomes without mutating customer finance." sectionLabel="Quality"><EmptyState title="Access restricted" message="You do not have permission to view supplier claims." /></PageFrame>;
  return <PageFrame title="Supplier claims" subtitle="Track credit, replacement, refund, and external resolutions against supplier returns." sectionLabel="Quality">{error ? <InlineError message={error} onRetry={load} /> : items === null ? <LoadingBlock label="Loading supplier claims" /> : items.length ? <section className="panel tablePanel qualityPanel"><div className="tableScroll"><table><thead><tr><th>{t("Claim")}</th><th>{t("Quantity")}</th><th>{t("Historical value")}</th><th>{t("Resolution")}</th><th>{t("Actions")}</th></tr></thead><tbody>{items.map((claim) => <ClaimRow key={claim.id} claim={claim} onChanged={load} />)}</tbody></table></div></section> : <EmptyState title="No supplier claims" message="Claims will appear after a supplier return is acknowledged." />}</PageFrame>;
}

function ClaimRow({ claim, onChanged }: { claim: SupplierClaim; onChanged: () => void }) {
  const { hasPermission } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = async (operation: () => Promise<SupplierClaim>) => { setBusy(true); setError(""); try { await operation(); onChanged(); } catch (cause) { setError(errorMessage(cause)); } finally { setBusy(false); } };
  return <tr><td><strong>{claim.reference}</strong><span className="tableSubtext">{claim.return_id.slice(0, 8)}...</span>{error ? <span className="tableSubtext">{error}</span> : null}</td><td>{claim.claimed_quantity}</td><td>{claim.claim_value == null ? "Incomplete" : formatMoney(String(claim.claim_value), claim.currency_code || "DZD")}</td><td><StatusBadge status={claim.resolution_type || claim.status} /></td><td className="qualityActions">{claim.status === "open" && hasPermission("quality.supplier_claim.manage") ? <button className="secondaryButton compactButton" disabled={busy} onClick={() => void run(() => submitSupplierClaim(claim.id, key()))}>Submit</button> : null}{["submitted", "supplier_acknowledged", "under_review"].includes(claim.status) && hasPermission("quality.supplier_claim.resolve") ? <button className="primaryButton compactButton" disabled={busy} onClick={() => void run(() => resolveSupplierClaim(claim.id, { resolution_type: "credit_note", resolution_reference: "Pending supplier reference", idempotency_key: key() }))}>Record resolution</button> : null}</td></tr>;
}
