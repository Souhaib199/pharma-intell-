import { useEffect, useState, type ReactNode } from "react";
import { ArrowLeft, Building2, Link2, Mail, Pencil, Phone } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { deleteSupplier, getSupplier, getSupplierProducts, updateSupplier } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { ConfirmDeleteModal, EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import { useToast } from "../../components/ui/ToastContext";
import type { Product, Supplier } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";
import { SupplierForm } from "./SupplierForm";

const dateTime = (value: string) => new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
const valueOrDash = (value: string | null | undefined) => value || "Not provided";

export function SupplierDetailPage() {
  const { supplierId } = useParams();
  const { hasPermission } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();
  const [supplier, setSupplier] = useState<Supplier | null>(null);
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const canRead = hasPermission("suppliers.read");
  const canManage = hasPermission("suppliers.manage");
  const canDelete = hasPermission("suppliers.delete");

  function load() {
    if (!supplierId) return;
    setLoading(true); setError("");
    Promise.all([getSupplier(supplierId), getSupplierProducts(supplierId)])
      .then(([nextSupplier, nextProducts]) => { setSupplier(nextSupplier); setProducts(nextProducts); })
      .catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Supplier could not be loaded."))
      .finally(() => setLoading(false));
  }
  useEffect(load, [supplierId]);

  async function remove() {
    if (!supplierId) return;
    setDeleting(true);
    try { await deleteSupplier(supplierId); notify("success", "Supplier deleted."); navigate("/app/suppliers"); }
    catch (cause) { notify("error", cause instanceof ApiClientError ? cause.message : "Supplier could not be deleted."); }
    finally { setDeleting(false); }
  }

  if (!canRead) return <PageFrame title="Supplier" subtitle="View supplier details." sectionLabel="Catalog"><EmptyState title="Access restricted" message="You do not have permission to view suppliers." /></PageFrame>;
  if (loading) return <PageFrame title="Supplier" subtitle="View supplier details." sectionLabel="Catalog"><LoadingBlock label="Loading supplier" /></PageFrame>;
  if (error || !supplier) return <PageFrame title="Supplier" subtitle="View supplier details." sectionLabel="Catalog"><InlineError message={error || "Supplier could not be found."} onRetry={load} /></PageFrame>;

  return <PageFrame title={supplier.display_name || supplier.legal_name} subtitle={`${supplier.supplier_code} · Supplier record`} sectionLabel="Catalog">
    <div className="detailBackRow"><Link className="quietLink" to="/app/suppliers"><ArrowLeft size={15} />Back to suppliers</Link><div className="detailActions"><StatusBadge status={supplier.status} />{canManage ? <button className="primaryButton" onClick={() => setEditing(true)}><Pencil size={16} />Edit supplier</button> : null}{canDelete ? <button className="dangerButton" onClick={() => setDeleting(true)}>Delete supplier</button> : null}</div></div>
    <div className="detailGrid catalogDetailGrid"><section className="panel detailPanel"><div className="detailHero"><span className="detailIcon supplierDetailIcon"><Building2 size={22} /></span><div><p className="eyebrow">Commercial supplier</p><h2>{supplier.display_name || supplier.legal_name}</h2><p>{supplier.supplier_code} · {supplier.country_code}</p></div></div><div className="detailSections"><DetailSection icon={<Building2 size={17} />} title="Business identity"><DetailRow label="Legal name" value={supplier.legal_name} /><DetailRow label="Display name" value={supplier.display_name} /><DetailRow label="Country" value={supplier.country_code} /><DetailRow label="Business address" value={supplier.address} /></DetailSection><DetailSection icon={<Mail size={17} />} title="Business contact"><DetailRow label="Email" value={supplier.business_email} /><DetailRow label="Phone" value={supplier.business_phone} /></DetailSection><DetailSection icon={<Link2 size={17} />} title="Record history"><DetailRow label="Created" value={dateTime(supplier.created_at)} /><DetailRow label="Last updated" value={dateTime(supplier.updated_at)} /></DetailSection></div></section><aside className="panel detailAside"><p className="eyebrow">Product network</p><h2>{products.length} linked product{products.length === 1 ? "" : "s"}</h2><p>Supplier relationships stay separate from product master data and can grow into purchasing workflows later.</p><div className="detailAsideNote"><Phone size={16} /><span>Contact details are limited to business information in this foundation.</span></div></aside></div>
    <section className="panel relationshipPanel"><div className="sectionHeader"><div><p className="eyebrow">Linked products</p><h2>Catalog sources</h2></div><span className="relationshipCount">{products.length} linked</span></div>{products.length ? <div className="relationshipList">{products.map((product) => <Link className="relationshipRow relationshipLink" key={product.id} to={`/app/products/${product.id}`}><span className="relationshipIcon"><Link2 size={16} /></span><div><strong>{product.commercial_name}</strong><span>{product.product_code} · {product.category.replaceAll("_", " ")}</span></div><ArrowLeft className="relationshipArrow" size={16} /></Link>)}</div> : <EmptyState title="No products linked" message="Product relationships will appear here when assigned." />}</section>
    {editing ? <SupplierForm supplier={supplier} onClose={() => setEditing(false)} onSaved={(next) => { setEditing(false); setSupplier(next); notify("success", "Supplier updated."); }} /> : null}
    {deleting ? <ConfirmDeleteModal recordName={supplier.display_name || supplier.legal_name} onClose={() => setDeleting(false)} onConfirm={() => void remove()} /> : null}
  </PageFrame>;
}

function DetailSection({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) { return <section className="detailSection"><div className="detailSectionTitle"><span className="detailSectionIcon">{icon}</span><h3>{title}</h3></div><div className="detailRows">{children}</div></section>; }
function DetailRow({ label, value }: { label: string; value: string | null | undefined }) { return <div className="detailRow"><span>{label}</span><strong>{valueOrDash(value)}</strong></div>; }
