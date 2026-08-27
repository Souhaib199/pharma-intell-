import { useEffect, useState } from "react";
import { ArrowLeft, CheckCircle2, PackageCheck, XCircle } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { allocateOrder, cancelOrder, confirmOrder, deleteOrder, getOrder, submitOrder } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { ConfirmDeleteModal, EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import type { Order } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

const dateTime = (value: string | null) => value ? new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value)) : "Not yet";

export function OrderDetailPage() {
  const { orderId } = useParams();
  const { hasPermission } = useAuth();
  const canManage = hasPermission("orders.manage");
  const navigate = useNavigate();
  const [order, setOrder] = useState<Order | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const canDelete = hasPermission("orders.delete");
  const load = () => { if (orderId) getOrder(orderId).then(setOrder).catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Order could not be loaded.")); };
  useEffect(load, [orderId]);
  const act = async (operation: (id: string) => Promise<Order>) => { if (!orderId) return; setBusy(true); setError(""); try { setOrder(await operation(orderId)); } catch (cause) { setError(cause instanceof ApiClientError ? cause.message : "The order action could not be completed."); } finally { setBusy(false); } };
  const remove = async () => { if (!orderId) return; setDeleting(true); try { await deleteOrder(orderId); navigate("/app/orders"); } catch (cause) { setError(cause instanceof ApiClientError ? cause.message : "The order could not be deleted."); } finally { setDeleting(false); } };

  if (error && !order) return <PageFrame title="Order" subtitle="Review commercial order state." sectionLabel="Workspace"><InlineError message={error} onRetry={load} /></PageFrame>;
  if (!order) return <PageFrame title="Order" subtitle="Review commercial order state." sectionLabel="Workspace"><LoadingBlock label="Loading order" /></PageFrame>;
  return <PageFrame title={order.order_number} subtitle={`${order.pharmacy_name} · ${order.pharmacy_code}`} sectionLabel="Workspace">
    <div className="detailBackRow"><Link className="backLink" to="/app/orders"><ArrowLeft size={15} />Back to orders</Link><div className="detailActions">{canManage && order.status === "draft" ? <button className="secondaryButton" disabled={busy} onClick={() => void act(submitOrder)}>Submit</button> : null}{canManage && order.status === "submitted" ? <button className="primaryButton" disabled={busy} onClick={() => void act(confirmOrder)}><CheckCircle2 size={15} />Confirm</button> : null}{canManage && order.status === "confirmed" && order.allocation_status === "unallocated" ? <button className="primaryButton" disabled={busy} onClick={() => void act(allocateOrder)}><PackageCheck size={15} />Allocate FEFO</button> : null}{canManage && order.status !== "cancelled" ? <button className="dangerButton" disabled={busy} onClick={() => void act(cancelOrder)}><XCircle size={15} />Cancel</button> : null}{canDelete && order.status === "draft" ? <button className="dangerButton" disabled={busy} onClick={() => setDeleting(true)}>Delete order</button> : null}</div></div>
    {error ? <InlineError message={error} /> : null}
    <div className="detailGrid orderDetailGrid"><section className="sectionBlock detailPanel"><div className="detailHero"><div className="detailIcon"><PackageCheck size={22} /></div><div><h2>{order.pharmacy_name}</h2><p>{order.customer_reference || "No customer reference"}</p></div><StatusBadge status={order.status} /></div><div className="detailSections"><div className="detailSection"><div className="detailSectionTitle"><PackageCheck size={17} /><h3>Order lines</h3></div><div className="tableScroll"><table><thead><tr><th>Product</th><th>Qty</th><th>Unit price</th><th className="alignRight">Subtotal</th></tr></thead><tbody>{order.lines.map((line) => <tr key={line.id}><td><strong>{line.product_name}</strong><span className="tableSubtext">{line.product_code}</span></td><td>{line.requested_quantity}</td><td>{order.currency_code} {Number(line.unit_price).toFixed(2)}</td><td className="alignRight"><strong>{order.currency_code} {Number(line.line_subtotal).toFixed(2)}</strong></td></tr>)}</tbody></table></div></div><div className="detailSection"><div className="detailSectionTitle"><PackageCheck size={17} /><h3>FEFO reservations</h3></div>{order.reservations.length ? <div className="reservationList">{order.reservations.map((reservation) => <div className="reservationRow" key={reservation.id}><div><strong>{reservation.batch_number}</strong><span>{reservation.location_code}</span></div><strong>{reservation.quantity} units</strong><StatusBadge status={reservation.status} /></div>)}</div> : <EmptyState title="No reservations yet" message="Confirm the order, then allocate eligible stock by earliest expiry." />}</div></div></section><aside className="sectionBlock detailAside"><p className="eyebrow">Order summary</p><h2>{order.currency_code} {Number(order.grand_total).toFixed(2)}</h2><p>Commercial totals are snapshots from the effective price list at order creation.</p><div className="infoRows"><div><span>Status</span><StatusBadge status={order.status} /></div><div><span>Allocation</span><StatusBadge status={order.allocation_status} /></div><div><span>Created</span><strong>{dateTime(order.created_at)}</strong></div><div><span>Submitted</span><strong>{dateTime(order.submitted_at)}</strong></div><div><span>Confirmed</span><strong>{dateTime(order.confirmed_at)}</strong></div><div><span>Cancelled</span><strong>{dateTime(order.cancelled_at)}</strong></div></div></aside></div>
    {deleting ? <ConfirmDeleteModal recordName={order.order_number} onClose={() => setDeleting(false)} onConfirm={() => void remove()} /> : null}
  </PageFrame>;
}
