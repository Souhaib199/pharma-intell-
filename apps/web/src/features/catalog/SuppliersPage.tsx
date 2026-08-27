import { useEffect, useState } from "react";
import { ArrowRight, ChevronLeft, ChevronRight, Link2, Plus, Search, SlidersHorizontal } from "lucide-react";
import { Link } from "react-router-dom";

import { getSuppliers } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import { useToast } from "../../components/ui/ToastContext";
import type { Supplier, SupplierStatus } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";
import { SupplierForm } from "./SupplierForm";

const PAGE_SIZE = 25;
const dateOnly = (value: string) => new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date(value));

export function SuppliersPage() {
  const { hasPermission } = useAuth();
  const { notify } = useToast();
  const [items, setItems] = useState<Supplier[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<SupplierStatus | "">("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [editorOpen, setEditorOpen] = useState(false);
  const canRead = hasPermission("suppliers.read");
  const canManage = hasPermission("suppliers.manage");

  function load() {
    setLoading(true);
    setError("");
    getSuppliers(page, PAGE_SIZE, { search, status })
      .then((result) => { setItems(result.items); setTotal(result.total); })
      .catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Suppliers could not be loaded."))
      .finally(() => setLoading(false));
  }

  useEffect(load, [page, search, status]);
  if (!canRead) return <PageFrame title="Suppliers" subtitle="Manage commercial sources for this workspace." sectionLabel="Catalog"><EmptyState title="Access restricted" message="You do not have permission to view suppliers." /></PageFrame>;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  return <PageFrame title="Suppliers" subtitle="Maintain the commercial sources that connect products to purchasing workflows." sectionLabel="Catalog">
    <div className="toolbar catalogToolbar"><div className="toolbarIntro"><SlidersHorizontal size={17} /><strong>{total} supplier{total === 1 ? "" : "s"}</strong></div><div className="searchWrap"><Search size={17} /><input aria-label="Search suppliers" placeholder="Search name, code, email, or phone" value={search} onChange={(event) => { setPage(1); setSearch(event.target.value); }} /></div><select className="selectInput" aria-label="Filter suppliers by status" value={status} onChange={(event) => { setPage(1); setStatus(event.target.value as SupplierStatus | ""); }}><option value="">All statuses</option><option value="active">Active</option><option value="inactive">Inactive</option></select>{canManage ? <button className="primaryButton" onClick={() => setEditorOpen(true)}><Plus size={17} />Add supplier</button> : null}</div>
    <section className="panel tablePanel catalogPanel">{error ? <InlineError message={error} onRetry={load} /> : loading ? <LoadingBlock label="Loading suppliers" /> : items.length === 0 ? <EmptyState title="No suppliers found" message={search || status ? "Try clearing a filter or searching another term." : "Add the first supplier to this catalog."} action={canManage ? <button className="primaryButton emptyAction" onClick={() => setEditorOpen(true)}><Plus size={16} />Add supplier</button> : null} /> : <><div className="tableScroll catalogTable"><table><thead><tr><th>Supplier</th><th>Business contact</th><th>Country</th><th>Products</th><th>Status</th><th>Updated</th><th className="alignRight">Open</th></tr></thead><tbody>{items.map((supplier) => <tr key={supplier.id}><td><div className="personCell"><span className="avatar avatarSmall supplierAvatar"><Link2 size={15} /></span><div><strong>{supplier.display_name || supplier.legal_name}</strong><span className="monoText">{supplier.supplier_code}</span></div></div></td><td>{supplier.business_email || supplier.business_phone || "Not provided"}<span className="tableSubtext">{supplier.legal_name}</span></td><td>{supplier.country_code}</td><td>{supplier.product_count ? `${supplier.product_count} linked` : "None linked"}</td><td><StatusBadge status={supplier.status} /></td><td>{dateOnly(supplier.updated_at)}</td><td className="alignRight"><Link className="iconButton" aria-label={`Open ${supplier.display_name || supplier.legal_name}`} title="Open supplier" to={`/app/suppliers/${supplier.id}`}><ArrowRight size={17} /></Link></td></tr>)}</tbody></table></div><div className="catalogMobileList">{items.map((supplier) => <Link className="catalogMobileCard" key={supplier.id} to={`/app/suppliers/${supplier.id}`}><div className="catalogMobileTop"><span className="monoText">{supplier.supplier_code}</span><StatusBadge status={supplier.status} /></div><strong>{supplier.display_name || supplier.legal_name}</strong><span>{supplier.legal_name}</span><span>{supplier.business_email || supplier.business_phone || "Business contact not set"}</span><span>{supplier.product_count ? `${supplier.product_count} linked products` : "No products linked"}</span><span className="mobileCardLink">Open supplier <ArrowRight size={15} /></span></Link>)}</div><div className="pagination"><span>{(page - 1) * PAGE_SIZE + 1}-{Math.min(page * PAGE_SIZE, total)} of {total}</span><div><button className="iconButton" aria-label="Previous page" title="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronLeft size={17} /></button><button className="iconButton" aria-label="Next page" title="Next page" disabled={page >= pages} onClick={() => setPage(page + 1)}><ChevronRight size={17} /></button></div></div></>}</section>
    {editorOpen ? <SupplierForm supplier={null} onClose={() => setEditorOpen(false)} onSaved={(supplier) => { setEditorOpen(false); setItems((current) => [supplier, ...current]); setTotal((current) => current + 1); notify("success", "Supplier created."); }} /> : null}
  </PageFrame>;
}
