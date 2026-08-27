import { useEffect, useState } from "react";
import { DollarSign, Plus } from "lucide-react";

import { createPrice, deletePrice, getPrices, getProducts, updatePrice } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { ConfirmDeleteModal, EmptyState, InlineError, LoadingBlock } from "../../components/ui/Feedback";
import type { Price, Product } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

export function PricingPage() {
  const { hasPermission } = useAuth();
  const canRead = hasPermission("pricing.read");
  const canManage = hasPermission("pricing.manage");
  const [prices, setPrices] = useState<Price[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [productId, setProductId] = useState("");
  const [unitPrice, setUnitPrice] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(canRead);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState<Price | null>(null);
  const canDelete = hasPermission("pricing.delete");
  const load = () => { if (!canRead) return; setLoading(true); Promise.all([getPrices(1, 100), getProducts(1, 100, { status: "active" })]).then(([pricePage, productPage]) => { setPrices(pricePage.items); setProducts(productPage.items); }).catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Pricing could not be loaded.")).finally(() => setLoading(false)); };
  useEffect(load, [canRead]);
  const add = async (event: React.FormEvent) => { event.preventDefault(); if (!productId || !unitPrice) return; setSaving(true); setError(""); try { await createPrice({ product_id: productId, currency_code: prices[0]?.currency_code || "DZD", unit_price: unitPrice }); setProductId(""); setUnitPrice(""); load(); } catch (cause) { setError(cause instanceof ApiClientError ? cause.message : "Price could not be saved."); } finally { setSaving(false); } };
  const savePrice = async (price: Price, value: string) => { try { const updated = await updatePrice(price.id, { unit_price: value }); setPrices((current) => current.map((item) => item.id === price.id ? updated : item)); } catch (cause) { setError(cause instanceof ApiClientError ? cause.message : "Price could not be updated."); } };
  const remove = async () => { if (!deleting) return; try { await deletePrice(deleting.id); setPrices((current) => current.filter((item) => item.id !== deleting.id)); setDeleting(null); } catch (cause) { setError(cause instanceof ApiClientError ? cause.message : "Price could not be deleted."); } };
  if (!canRead) return <PageFrame title="Pricing" subtitle="Maintain effective-dated product prices." sectionLabel="Catalog"><EmptyState title="Access restricted" message="You do not have permission to view pricing." /></PageFrame>;
  return <PageFrame title="Pricing" subtitle="Maintain tenant prices that are captured on every pharmacy order." sectionLabel="Catalog">
    {error ? <InlineError message={error} onRetry={load} /> : null}
    {canManage ? <section className="sectionBlock priceCreatePanel"><div className="sectionHeader"><div><p className="eyebrow">Effective price</p><h2>Add a product price</h2></div><DollarSign size={20} /></div><form className="toolbar priceForm" onSubmit={add}><select className="selectInput" aria-label="Product for price" value={productId} onChange={(event) => setProductId(event.target.value)}><option value="">Choose product</option>{products.filter((product) => !prices.some((price) => price.product_id === product.id && price.active)).map((product) => <option key={product.id} value={product.id}>{product.product_code} · {product.commercial_name}</option>)}</select><input className="textInput priceInput" aria-label="Unit price" type="number" min="0" step="0.01" placeholder="Unit price" value={unitPrice} onChange={(event) => setUnitPrice(event.target.value)} /><button className="primaryButton" disabled={saving} type="submit"><Plus size={15} />{saving ? "Saving..." : "Add price"}</button></form></section> : null}
    {loading ? <LoadingBlock label="Loading prices" /> : prices.length ? <section className="sectionBlock tablePanel pricePanel"><div className="tableScroll"><table><thead><tr><th>Product</th><th>Currency</th><th>Unit price</th><th>Effective from</th><th>Status</th><th /></tr></thead><tbody>{prices.map((price) => <tr key={price.id}><td><strong>{price.product_name}</strong><span className="tableSubtext">{price.product_code}</span></td><td>{price.currency_code}</td><td>{canManage ? <input className="tableInput" aria-label={`Price for ${price.product_name}`} defaultValue={Number(price.unit_price).toFixed(2)} onBlur={(event) => { if (event.target.value !== Number(price.unit_price).toFixed(2)) void savePrice(price, event.target.value); }} /> : <strong>{Number(price.unit_price).toFixed(2)}</strong>}</td><td>{price.effective_from}</td><td>{price.active ? "Active" : "Inactive"}</td><td className="alignRight">{price.effective_to || "Open ended"}{canDelete ? <button className="dangerButton compactButton" onClick={() => setDeleting(price)}>Delete price</button> : null}</td></tr>)}</tbody></table></div></section> : <section className="sectionBlock"><EmptyState title="No prices configured" message="Add an effective price before creating pharmacy orders." /></section>}
    {deleting ? <ConfirmDeleteModal recordName={`${deleting.product_name} price`} onClose={() => setDeleting(null)} onConfirm={() => void remove()} /> : null}
  </PageFrame>;
}
