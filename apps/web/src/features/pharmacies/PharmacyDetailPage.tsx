import { useEffect, useState, type ReactNode } from "react";
import { ArrowLeft, Building2, CalendarDays, Edit3, Mail, MapPin, Phone } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { deletePharmacy, getPharmacy, getPharmacyBalance } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { ConfirmDeleteModal, EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import { useToast } from "../../components/ui/ToastContext";
import type { Pharmacy, ReceivablesSummary } from "../../types/api";
import { formatMoney } from "../../lib/format";
import { PageFrame } from "../admin/OverviewPage";
import { PharmacyForm } from "./PharmacyForm";

const dateTime = (value: string) => new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
const valueOrDash = (value: string | null) => value || "Not provided";

export function PharmacyDetailPage() {
  const { pharmacyId } = useParams();
  const { hasPermission } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();
  const [pharmacy, setPharmacy] = useState<Pharmacy | null>(null);
  const [balance, setBalance] = useState<ReceivablesSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const canRead = hasPermission("pharmacies.read");
  const canManage = hasPermission("pharmacies.manage");
  const canDelete = hasPermission("pharmacies.delete");
  function load() { if (!pharmacyId) return; setLoading(true); setError(""); getPharmacy(pharmacyId).then(setPharmacy).catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Pharmacy could not be loaded.")).finally(() => setLoading(false)); }
  useEffect(load, [pharmacyId]);
  useEffect(() => { if (pharmacyId && hasPermission("receivables.read")) getPharmacyBalance(pharmacyId).then(setBalance).catch(() => setBalance(null)); }, [pharmacyId, hasPermission]);
  async function remove() { if (!pharmacyId) return; setDeleting(true); try { await deletePharmacy(pharmacyId); notify("success", "Pharmacy deleted."); navigate("/app/pharmacies"); } catch (cause) { notify("error", cause instanceof ApiClientError ? cause.message : "Pharmacy could not be deleted."); } finally { setDeleting(false); } }
  if (!canRead) return <PageFrame title="Pharmacy" subtitle="View professional customer details."><EmptyState title="Access restricted" message="You do not have permission to view pharmacies." /></PageFrame>;
  if (loading) return <PageFrame title="Pharmacy" subtitle="View professional customer details."><LoadingBlock label="Loading pharmacy" /></PageFrame>;
  if (error || !pharmacy) return <PageFrame title="Pharmacy" subtitle="View professional customer details."><InlineError message={error || "Pharmacy could not be found."} onRetry={load} /></PageFrame>;
  return <PageFrame title={pharmacy.trade_name || pharmacy.legal_name} subtitle={`${pharmacy.customer_code} · Professional customer`}>
    <div className="detailBackRow"><Link className="quietLink" to="/app/pharmacies"><ArrowLeft size={15} />Back to pharmacies</Link><div className="detailActions"><StatusBadge status={pharmacy.status} />{canManage ? <button className="primaryButton" onClick={() => setEditing(true)}><Edit3 size={16} />Edit pharmacy</button> : null}{canDelete ? <button className="dangerButton" onClick={() => setDeleting(true)}>Delete pharmacy</button> : null}</div></div>
    <div className="detailGrid"><section className="panel detailPanel"><div className="detailHero"><span className="detailIcon"><Building2 size={22} /></span><div><p className="eyebrow">Customer record</p><h2>{pharmacy.legal_name}</h2><p>{pharmacy.trade_name ? `${pharmacy.trade_name} · ` : ""}{pharmacy.customer_code}</p></div></div><div className="detailSections"><DetailSection icon={<MapPin size={17} />} title="Location"><DetailRow label="Country" value={pharmacy.country_code} /><DetailRow label="Region / wilaya" value={pharmacy.region_name || pharmacy.region_code} /><DetailRow label="City / locality" value={pharmacy.locality} /><DetailRow label="Postal address" value={pharmacy.postal_address} /></DetailSection><DetailSection icon={<Phone size={17} />} title="Business contact"><DetailRow label="Phone" value={pharmacy.business_phone} /><DetailRow label="Email" value={pharmacy.business_email} /></DetailSection><DetailSection icon={<CalendarDays size={17} />} title="Record history"><DetailRow label="Created" value={dateTime(pharmacy.created_at)} /><DetailRow label="Last updated" value={dateTime(pharmacy.updated_at)} /></DetailSection></div></section><aside className="panel detailAside"><p className="eyebrow">Operational foundation</p><h2>One customer record, ready to grow.</h2><p>This workspace is ready to connect future orders, invoices, delivery activity, and customer insight to this pharmacy.</p><div className="detailAsideNote"><Mail size={16} /><span>Business contact details are limited to what commercial operations need.</span></div></aside></div>
    {hasPermission("receivables.read") ? <section className="sectionBlock pharmacyFinancePanel"><div className="sectionHeader"><div><p className="eyebrow">Finance</p><h2>Customer receivables</h2></div><Link className="quietLink" to="/app/receivables">Open receivables <ArrowLeft size={15} /></Link></div>{balance ? <div className="financeBalanceGrid"><div><span>Outstanding</span><strong>{formatMoney(balance.outstanding, balance.currency_code)}</strong></div><div><span>Overdue</span><strong>{formatMoney(balance.overdue, balance.currency_code)}</strong></div><div><span>Invoiced</span><strong>{formatMoney(balance.total_invoiced, balance.currency_code)}</strong></div><div><span>Paid</span><strong>{formatMoney(balance.total_paid, balance.currency_code)}</strong></div></div> : <LoadingBlock label="Loading receivables" />}</section> : null}
    {editing ? <PharmacyForm pharmacy={pharmacy} onClose={() => setEditing(false)} onSaved={(next) => { setEditing(false); setPharmacy(next); notify("success", "Pharmacy updated."); }} /> : null}
    {deleting ? <ConfirmDeleteModal recordName={pharmacy.trade_name || pharmacy.legal_name} onClose={() => setDeleting(false)} onConfirm={() => void remove()} /> : null}
  </PageFrame>;
}

function DetailSection({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) { return <section className="detailSection"><div className="detailSectionTitle"><span className="detailSectionIcon">{icon}</span><h3>{title}</h3></div><div className="detailRows">{children}</div></section>; }
function DetailRow({ label, value }: { label: string; value: string | null | undefined }) { return <div className="detailRow"><span>{label}</span><strong>{valueOrDash(value ?? null)}</strong></div>; }
