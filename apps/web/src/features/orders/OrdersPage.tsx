import { useEffect, useState } from "react";
import { ClipboardList, Plus, Search } from "lucide-react";
import { Link } from "react-router-dom";

import { getOrders } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import type { Order, OrderStatus } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

const dateTime = (value: string) => new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date(value));

export function OrdersPage() {
  const { hasPermission } = useAuth();
  const canRead = hasPermission("orders.read");
  const canManage = hasPermission("orders.manage");
  const [orders, setOrders] = useState<Order[]>([]);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<OrderStatus | "">("");
  const [loading, setLoading] = useState(canRead);
  const [error, setError] = useState("");

  const load = () => {
    if (!canRead) return;
    setLoading(true);
    getOrders(1, 50, { search, status })
      .then((result) => setOrders(result.items))
      .catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Orders could not be loaded."))
      .finally(() => setLoading(false));
  };
  useEffect(load, [canRead, status]);

  if (!canRead) return <PageFrame title="Orders" subtitle="Create and follow pharmacy supply orders." sectionLabel="Workspace"><EmptyState title="Access restricted" message="You do not have permission to view orders." /></PageFrame>;
  return <PageFrame title="Orders" subtitle="Create a commercial order, then move it through confirmation and stock allocation." sectionLabel="Workspace">
    <div className="toolbar orderToolbar"><div className="toolbarIntro"><ClipboardList size={18} /><strong>{orders.length} visible orders</strong></div><form className="searchWrap" onSubmit={(event) => { event.preventDefault(); load(); }}><Search size={16} /><input className="searchInput" aria-label="Search orders" placeholder="Search order or pharmacy" value={search} onChange={(event) => setSearch(event.target.value)} /></form><select className="selectInput" aria-label="Filter order status" value={status} onChange={(event) => setStatus(event.target.value as OrderStatus | "")}><option value="">All statuses</option><option value="draft">Draft</option><option value="submitted">Submitted</option><option value="confirmed">Confirmed</option><option value="cancelled">Cancelled</option></select>{canManage ? <Link className="primaryButton" to="/app/orders/new"><Plus size={16} />New order</Link> : null}</div>
    {error ? <InlineError message={error} onRetry={load} /> : loading ? <LoadingBlock label="Loading orders" /> : orders.length ? <section className="sectionBlock tablePanel orderPanel"><div className="tableScroll"><table><thead><tr><th>Order</th><th>Pharmacy</th><th>Status</th><th>Allocation</th><th>Total</th><th>Created</th></tr></thead><tbody>{orders.map((order) => <tr key={order.id}><td><Link className="tableLink" to={`/app/orders/${order.id}`}><strong>{order.order_number}</strong></Link><span className="tableSubtext">{order.lines.length} line{order.lines.length === 1 ? "" : "s"}</span></td><td><strong>{order.pharmacy_name}</strong><span className="tableSubtext">{order.pharmacy_code}</span></td><td><StatusBadge status={order.status} /></td><td><StatusBadge status={order.allocation_status} /></td><td><strong>{order.currency_code} {Number(order.grand_total).toFixed(2)}</strong></td><td>{dateTime(order.created_at)}</td></tr>)}</tbody></table></div></section> : <section className="sectionBlock"><EmptyState title="No orders yet" message="Create an order when a pharmacy is ready to replenish stock." action={canManage ? <Link className="primaryButton emptyAction" to="/app/orders/new"><Plus size={16} />Create first order</Link> : undefined} /></section>}
  </PageFrame>;
}
