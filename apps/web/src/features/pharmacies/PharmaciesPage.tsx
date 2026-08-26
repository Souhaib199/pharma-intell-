import { useEffect, useState } from "react";
import { ArrowRight, Building2, ChevronLeft, ChevronRight, Mail, Phone, Plus, Search, SlidersHorizontal } from "lucide-react";
import { Link } from "react-router-dom";

import { getPharmacies } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import { useToast } from "../../components/ui/ToastContext";
import type { Pharmacy, PharmacyStatus } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";
import { PharmacyForm } from "./PharmacyForm";

const PAGE_SIZE = 25;
const dateOnly = (value: string) => new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date(value));
const location = (pharmacy: Pharmacy) => [pharmacy.locality, pharmacy.region_name || pharmacy.region_code].filter(Boolean).join(", ") || "Location not set";
const contact = (pharmacy: Pharmacy) => pharmacy.business_phone || pharmacy.business_email || "No business contact";

export function PharmaciesPage() {
  const { hasPermission } = useAuth();
  const { notify } = useToast();
  const [items, setItems] = useState<Pharmacy[]>([]); const [total, setTotal] = useState(0); const [page, setPage] = useState(1);
  const [search, setSearch] = useState(""); const [status, setStatus] = useState<PharmacyStatus | "">(""); const [region, setRegion] = useState(""); const [locality, setLocality] = useState("");
  const [loading, setLoading] = useState(true); const [error, setError] = useState(""); const [editorOpen, setEditorOpen] = useState(false);
  const canRead = hasPermission("pharmacies.read"); const canManage = hasPermission("pharmacies.manage");

  function load() {
    setLoading(true); setError("");
    getPharmacies(page, PAGE_SIZE, { search, status, region, locality }).then((result) => { setItems(result.items); setTotal(result.total); }).catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Pharmacies could not be loaded.")).finally(() => setLoading(false));
  }
  useEffect(load, [page, search, status, region, locality]);

  if (!canRead) return <PageFrame title="Pharmacies" subtitle="Manage professional customers in this workspace."><EmptyState title="Access restricted" message="You do not have permission to view pharmacies." /></PageFrame>;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  return <PageFrame title="Pharmacies" subtitle="Manage the professional customers who purchase from this workspace.">
    <div className="toolbar pharmacyToolbar"><div className="toolbarIntro"><SlidersHorizontal size={17} /><strong>{total} customer{total === 1 ? "" : "s"}</strong></div><div className="searchWrap"><Search size={17} /><input aria-label="Search pharmacies" placeholder="Search name, code, phone, or email" value={search} onChange={(event) => { setPage(1); setSearch(event.target.value); }} /></div><select className="selectInput" aria-label="Filter pharmacies by status" value={status} onChange={(event) => { setPage(1); setStatus(event.target.value as PharmacyStatus | ""); }}><option value="">All statuses</option><option value="active">Active</option><option value="inactive">Inactive</option><option value="suspended">Suspended</option></select><input className="textInput pharmacyFilterInput" aria-label="Filter pharmacies by region" placeholder="Region / wilaya" value={region} onChange={(event) => { setPage(1); setRegion(event.target.value); }} />{canManage ? <button className="primaryButton" onClick={() => setEditorOpen(true)}><Plus size={17} />Add pharmacy</button> : null}</div>
    <section className="panel tablePanel pharmacyPanel">
      {error ? <InlineError message={error} onRetry={load} /> : loading ? <LoadingBlock label="Loading pharmacies" /> : items.length === 0 ? <EmptyState title="No pharmacies found" message={search || status || region || locality ? "Try clearing a filter or searching another term." : "Add the first professional customer to this workspace."} action={canManage ? <button className="primaryButton emptyAction" onClick={() => setEditorOpen(true)}><Plus size={16} />Add pharmacy</button> : null} /> : <>
        <div className="tableScroll pharmacyTable"><table><thead><tr><th>Customer</th><th>Pharmacy</th><th>Region / city</th><th>Business contact</th><th>Status</th><th>Updated</th><th className="alignRight">Open</th></tr></thead><tbody>{items.map((pharmacy) => <tr key={pharmacy.id}><td><span className="monoText">{pharmacy.customer_code}</span></td><td><div className="personCell"><span className="avatar avatarSmall pharmacyAvatar"><Building2 size={15} /></span><div><strong>{pharmacy.trade_name || pharmacy.legal_name}</strong><span>{pharmacy.trade_name ? pharmacy.legal_name : "Professional customer"}</span></div></div></td><td><span>{location(pharmacy)}</span><span className="tableSubtext">{pharmacy.country_code}</span></td><td><span>{contact(pharmacy)}</span><span className="tableSubtext">{pharmacy.business_phone ? <Phone size={12} /> : <Mail size={12} />} Business</span></td><td><StatusBadge status={pharmacy.status} /></td><td>{dateOnly(pharmacy.updated_at)}</td><td className="alignRight"><Link className="iconButton" aria-label={`Open ${pharmacy.trade_name || pharmacy.legal_name}`} title="Open pharmacy" to={`/app/pharmacies/${pharmacy.id}`}><ArrowRight size={17} /></Link></td></tr>)}</tbody></table></div>
        <div className="pharmacyMobileList">{items.map((pharmacy) => <Link className="pharmacyMobileCard" key={pharmacy.id} to={`/app/pharmacies/${pharmacy.id}`}><div className="pharmacyMobileTop"><span className="monoText">{pharmacy.customer_code}</span><StatusBadge status={pharmacy.status} /></div><strong>{pharmacy.trade_name || pharmacy.legal_name}</strong><span>{location(pharmacy)}</span><span>{contact(pharmacy)}</span><span className="mobileCardLink">Open customer <ArrowRight size={15} /></span></Link>)}</div>
        <div className="pagination"><span>{(page - 1) * PAGE_SIZE + 1}-{Math.min(page * PAGE_SIZE, total)} of {total}</span><div><button className="iconButton" aria-label="Previous page" title="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronLeft size={17} /></button><button className="iconButton" aria-label="Next page" title="Next page" disabled={page >= pages} onClick={() => setPage(page + 1)}><ChevronRight size={17} /></button></div></div>
      </>}
    </section>
    {editorOpen ? <PharmacyForm pharmacy={null} onClose={() => setEditorOpen(false)} onSaved={(next) => { setEditorOpen(false); setPage(1); setItems((current) => [next, ...current]); setTotal((current) => current + 1); notify("success", "Pharmacy created."); }} /> : null}
  </PageFrame>;
}
