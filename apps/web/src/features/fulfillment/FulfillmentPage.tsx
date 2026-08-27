import { useEffect, useState } from "react";
import { CheckSquare, PackageCheck } from "lucide-react";
import { Link, useParams } from "react-router-dom";

import { fulfillOrder, getFulfillment, getFulfillments, getOrders, getWarehouses } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { useDirtyForm } from "../../app/navigation/UnsavedChangesProvider";
import { EmptyState, InlineError, LoadingBlock, Modal, StatusBadge } from "../../components/ui/Feedback";
import type { Fulfillment, Order, Warehouse } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

const dateTime = (value: string) => new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));

export function FulfillmentPage() {
  const { hasPermission } = useAuth();
  const canRead = hasPermission("fulfillment.read");
  const canManage = hasPermission("fulfillment.manage");
  const [orders, setOrders] = useState<Order[]>([]);
  const [fulfillments, setFulfillments] = useState<Fulfillment[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [selected, setSelected] = useState<Order | null>(null);
  const [warehouseId, setWarehouseId] = useState("");
  const [loading, setLoading] = useState(canRead);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { markClean } = useDirtyForm(Boolean(selected && warehouseId));

  const load = () => {
    if (!canRead) return;
    setLoading(true);
    Promise.all([getOrders(1, 100, { status: "confirmed" }), getFulfillments(1, 100), getWarehouses(1, 100, { status: "active" })])
      .then(([orderPage, fulfillmentPage, warehousePage]) => { setOrders(orderPage.items); setFulfillments(fulfillmentPage.items); setWarehouses(warehousePage.items); })
      .catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Fulfillment data could not be loaded."))
      .finally(() => setLoading(false));
  };
  useEffect(load, [canRead]);
  const fulfilledOrderIds = new Set(fulfillments.map((item) => item.order_id));
  const reservableOrders = orders.filter((order) => order.allocation_status === "allocated" && !fulfilledOrderIds.has(order.id));

  async function submitFulfillment(event: React.FormEvent) {
    event.preventDefault();
    if (!selected || !warehouseId) return;
    setBusy(true); setError("");
    try { await fulfillOrder(selected.id, warehouseId); markClean(); setSelected(null); setWarehouseId(""); load(); }
    catch (cause) { setError(cause instanceof ApiClientError ? cause.message : "The order could not be fulfilled."); }
    finally { setBusy(false); }
  }

  if (!canRead) return <PageFrame title="Fulfillment" subtitle="Prepare allocated orders for dispatch." sectionLabel="Workspace"><EmptyState title="Access restricted" message="You do not have permission to view fulfillment." /></PageFrame>;
  return <PageFrame title="Fulfillment" subtitle="Convert an allocated reservation into a prepared shipment and reconcile stock atomically." sectionLabel="Workspace">
    {error ? <InlineError message={error} onRetry={load} /> : null}
    {loading ? <LoadingBlock label="Loading fulfillment queue" /> : <>
      <div className="toolbar fulfillmentToolbar"><div className="toolbarIntro"><PackageCheck size={18} /><strong>{reservableOrders.length} orders ready to prepare</strong></div><span className="toolbarMeta">{fulfillments.length} prepared or completed</span></div>
      {reservableOrders.length ? <section className="sectionBlock tablePanel"><div className="tableScroll"><table><thead><tr><th>Order</th><th>Pharmacy</th><th>Lines</th><th>Allocation</th><th>Created</th><th /></tr></thead><tbody>{reservableOrders.map((order) => <tr key={order.id}><td><Link className="tableLink" to={`/app/orders/${order.id}`}>{order.order_number}</Link></td><td><strong>{order.pharmacy_name}</strong><span className="tableSubtext">{order.pharmacy_code}</span></td><td>{order.lines.length}</td><td><StatusBadge status={order.allocation_status} /></td><td>{dateTime(order.created_at)}</td><td>{canManage ? <button className="primaryButton compactButton" onClick={() => setSelected(order)}><CheckSquare size={15} />Fulfill</button> : null}</td></tr>)}</tbody></table></div></section> : <section className="sectionBlock"><EmptyState title="Nothing is ready for fulfillment" message="Confirmed orders appear here after their reservations are allocated." /></section>}
      <section className="sectionBlock"><div className="sectionHeader"><div><p className="eyebrow">Shipment history</p><h2>Prepared fulfillment</h2></div></div>{fulfillments.length ? <div className="activityList">{fulfillments.map((item) => <Link className="activityRow" key={item.id} to={`/app/fulfillment/${item.id}`}><span className="activityIcon"><PackageCheck size={16} /></span><div><strong>{item.order_number} · {item.pharmacy_name}</strong><span>{item.warehouse_name} · {item.lines.length} stock line{item.lines.length === 1 ? "" : "s"}</span></div><StatusBadge status={item.status} /></Link>)}</div> : <EmptyState title="No fulfillment records" message="Stock transitions will be visible here after the first preparation." />}</section>
    </>}
    {selected ? <Modal title={`Fulfill ${selected.order_number}`} onClose={() => setSelected(null)}><form className="modalForm" onSubmit={submitFulfillment}><p className="modalIntro">This action consumes the order reservations, decrements warehouse balances, and creates an immutable fulfillment movement.</p><label className="formField formFull"><span className="fieldLabel">Source warehouse</span><select className="selectInput" required value={warehouseId} onChange={(event) => setWarehouseId(event.target.value)}><option value="">Choose warehouse</option>{warehouses.map((warehouse) => <option key={warehouse.id} value={warehouse.id}>{warehouse.name} · {warehouse.warehouse_code}</option>)}</select></label><div className="formActions formFull"><button type="button" className="secondaryButton" onClick={() => setSelected(null)}>Cancel</button><button className="primaryButton" disabled={busy}>{busy ? "Preparing..." : "Confirm fulfillment"}</button></div></form></Modal> : null}
  </PageFrame>;
}

export function FulfillmentDetailPage() {
  const { hasPermission } = useAuth();
  const canRead = hasPermission("fulfillment.read");
  const { fulfillmentId: id = "" } = useParams();
  const [item, setItem] = useState<Fulfillment | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { if (canRead) getFulfillment(id).then(setItem).catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Fulfillment could not be loaded.")); }, [canRead, id]);
  if (!canRead) return <PageFrame title="Fulfillment detail" subtitle="Review stock consumed for a prepared shipment." sectionLabel="Workspace"><EmptyState title="Access restricted" message="You do not have permission to view fulfillment." /></PageFrame>;
  if (error) return <PageFrame title="Fulfillment detail" subtitle="Review stock consumed for a prepared shipment." sectionLabel="Workspace"><InlineError message={error} /></PageFrame>;
  if (!item) return <PageFrame title="Fulfillment detail" subtitle="Review stock consumed for a prepared shipment." sectionLabel="Workspace"><LoadingBlock label="Loading fulfillment" /></PageFrame>;
  return <PageFrame title={item.order_number} subtitle={`${item.pharmacy_name} · ${item.warehouse_name}`} sectionLabel="Fulfillment"><div className="detailHero sectionBlock"><div><p className="eyebrow">Fulfillment status</p><h2>{item.lines.length} reserved stock line{item.lines.length === 1 ? "" : "s"}</h2></div><StatusBadge status={item.status} /></div><section className="sectionBlock tablePanel"><div className="tableScroll"><table><thead><tr><th>Product</th><th>Batch</th><th>Location</th><th>Quantity</th></tr></thead><tbody>{item.lines.map((line) => <tr key={line.id}><td><strong>{line.product_name}</strong><span className="tableSubtext">{line.product_code}</span></td><td>{line.batch_number}</td><td>{line.location_code}</td><td><strong>{line.quantity}</strong></td></tr>)}</tbody></table></div></section></PageFrame>;
}
