import { useEffect, useMemo, useState } from "react";
import { ArrowLeft, Minus, Plus, ShoppingCart } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";

import { createOrder, getAvailability, getPharmacies, getPrices, getProducts } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { useDirtyForm } from "../../app/navigation/UnsavedChangesProvider";
import { EmptyState, InlineError, LoadingBlock } from "../../components/ui/Feedback";
import type { Availability, Pharmacy, Price, Product } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

type DraftLine = { productId: string; quantity: number };

export function OrderCreatePage() {
  const { hasPermission } = useAuth();
  const canManage = hasPermission("orders.manage");
  const navigate = useNavigate();
  const [pharmacies, setPharmacies] = useState<Pharmacy[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [prices, setPrices] = useState<Price[]>([]);
  const [lines, setLines] = useState<DraftLine[]>([]);
  const [pharmacyId, setPharmacyId] = useState("");
  const [customerReference, setCustomerReference] = useState("");
  const [notes, setNotes] = useState("");
  const [availability, setAvailability] = useState<Record<string, Availability>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const { markClean } = useDirtyForm(Boolean(lines.length || pharmacyId || customerReference || notes));
  const priceByProduct = useMemo(() => new Map(prices.map((price) => [price.product_id, price])), [prices]);

  useEffect(() => {
    if (!canManage) return;
    Promise.all([getPharmacies(1, 100, { status: "active" }), getProducts(1, 100, { status: "active" }), getPrices(1, 100, { active: true })])
      .then(([pharmacyPage, productPage, pricePage]) => { setPharmacies(pharmacyPage.items); setProducts(productPage.items); setPrices(pricePage.items); })
      .catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Order setup could not be loaded."))
      .finally(() => setLoading(false));
  }, [canManage]);

  const addLine = (productId: string) => {
    if (!productId || lines.some((line) => line.productId === productId)) return;
    setLines((current) => [...current, { productId, quantity: 1 }]);
    getAvailability(productId).then((result) => setAvailability((current) => ({ ...current, [productId]: result }))).catch(() => undefined);
  };
  const updateQuantity = (productId: string, quantity: number) => setLines((current) => current.map((line) => line.productId === productId ? { ...line, quantity: Math.max(1, quantity || 1) } : line));
  const total = lines.reduce((sum, line) => sum + Number(priceByProduct.get(line.productId)?.unit_price || 0) * line.quantity, 0);
  const currency = prices[0]?.currency_code || "DZD";

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!pharmacyId || !lines.length) { setError("Choose a pharmacy and add at least one product."); return; }
    setSaving(true); setError("");
    try {
      const order = await createOrder({ pharmacy_id: pharmacyId, lines: lines.map((line) => ({ product_id: line.productId, quantity: line.quantity })), customer_reference: customerReference || undefined, notes: notes || undefined });
      markClean();
      navigate(`/app/orders/${order.id}`);
    } catch (cause) { setError(cause instanceof ApiClientError ? cause.message : "The order could not be created."); } finally { setSaving(false); }
  };

  if (!canManage) return <PageFrame title="New order" subtitle="Create a pharmacy supply order." sectionLabel="Workspace"><EmptyState title="Access restricted" message="You do not have permission to create orders." /></PageFrame>;
  if (loading) return <PageFrame title="New order" subtitle="Create a pharmacy supply order." sectionLabel="Workspace"><LoadingBlock label="Loading order setup" /></PageFrame>;
  return <PageFrame title="New order" subtitle="Prices are calculated and captured by the server when the order is saved." sectionLabel="Workspace">
    <div className="detailBackRow"><Link className="backLink" to="/app/orders"><ArrowLeft size={15} />Back to orders</Link></div>
    {error ? <InlineError message={error} /> : null}
    <form className="orderCreateGrid" onSubmit={submit}><section className="sectionBlock orderComposer"><div className="sectionHeader"><div><p className="eyebrow">Commercial order</p><h2>Build the replenishment</h2></div><ShoppingCart size={21} /></div><div className="formGrid"><label className="formField formFull"><span className="fieldLabel">Pharmacy</span><select className="selectInput" aria-label="Pharmacy" value={pharmacyId} onChange={(event) => setPharmacyId(event.target.value)}><option value="">Choose a pharmacy</option>{pharmacies.map((pharmacy) => <option key={pharmacy.id} value={pharmacy.id}>{pharmacy.customer_code} · {pharmacy.trade_name || pharmacy.legal_name}</option>)}</select></label><label className="formField"><span className="fieldLabel">Customer reference</span><input className="textInput" value={customerReference} onChange={(event) => setCustomerReference(event.target.value)} placeholder="Optional reference" /></label><label className="formField"><span className="fieldLabel">Products</span><select className="selectInput" aria-label="Add product" value="" onChange={(event) => addLine(event.target.value)}><option value="">Add a product</option>{products.filter((product) => !lines.some((line) => line.productId === product.id) && priceByProduct.has(product.id)).map((product) => <option key={product.id} value={product.id}>{product.product_code} · {product.commercial_name}</option>)}</select></label></div><div className="orderLineList">{lines.length ? lines.map((line) => { const product = products.find((item) => item.id === line.productId); const price = priceByProduct.get(line.productId); const stock = availability[line.productId]; return <div className="orderLine" key={line.productId}><div><strong>{product?.commercial_name}</strong><span>{product?.product_code} · {price?.currency_code} {Number(price?.unit_price || 0).toFixed(2)}</span>{stock ? <small>{stock.available} available after reservations</small> : null}</div><div className="quantityControl"><button type="button" className="iconButton" aria-label={`Decrease ${product?.commercial_name}`} onClick={() => updateQuantity(line.productId, line.quantity - 1)}><Minus size={15} /></button><input aria-label={`Quantity ${product?.commercial_name}`} type="number" min="1" value={line.quantity} onChange={(event) => updateQuantity(line.productId, Number(event.target.value))} /><button type="button" className="iconButton" aria-label={`Increase ${product?.commercial_name}`} onClick={() => updateQuantity(line.productId, line.quantity + 1)}><Plus size={15} /></button></div><strong className="lineTotal">{currency} {(Number(price?.unit_price || 0) * line.quantity).toFixed(2)}</strong></div>; }) : <EmptyState title="No products added" message="Choose a priced product to start this order." />}</div><label className="formField formFull"><span className="fieldLabel">Notes</span><textarea className="textArea" value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Optional fulfillment note" /></label><div className="formActions"><Link className="secondaryButton" to="/app/orders">Cancel</Link><button className="primaryButton" type="submit" disabled={saving}>{saving ? "Saving..." : "Create draft order"}</button></div></section><aside className="sectionBlock orderSummary"><p className="eyebrow">Server-priced total</p><h2>{currency} {total.toFixed(2)}</h2><p>Unit prices are read from the effective tenant price list. The browser never submits an authoritative price.</p><div className="infoRows"><div><span>Line items</span><strong>{lines.length}</strong></div><div><span>Allocation</span><strong>After confirmation</strong></div></div></aside></form>
  </PageFrame>;
}
