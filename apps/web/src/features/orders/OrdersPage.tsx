import { useEffect, useMemo, useState } from "react";
import { CalendarDays, ChevronRight, ClipboardList, Plus, Search, SlidersHorizontal } from "lucide-react";
import { Link } from "react-router-dom";

import { getOrders } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import { useI18n } from "../../lib/i18n";
import type { Order, OrderStatus } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

type DateRange = "" | "7" | "30" | "90";
const dateTime = (value: string, language: string) => new Intl.DateTimeFormat(language === "fr" ? "fr-DZ" : "en-DZ", { dateStyle: "medium" }).format(new Date(value));
const isInRange = (value: string, range: DateRange) => !range || new Date(value).getTime() >= Date.now() - Number(range) * 24 * 60 * 60 * 1000;

export function OrdersPage() {
  const { hasPermission } = useAuth(); const { language, t } = useI18n(); const canRead = hasPermission("orders.read"); const canManage = hasPermission("orders.manage");
  const [orders, setOrders] = useState<Order[]>([]); const [search, setSearch] = useState(""); const [status, setStatus] = useState<OrderStatus | "">(""); const [customerType, setCustomerType] = useState(""); const [dateRange, setDateRange] = useState<DateRange>(""); const [loading, setLoading] = useState(canRead); const [error, setError] = useState("");
  const load = () => { if (!canRead) return; setLoading(true); setError(""); getOrders(1, 50, { search, status }).then((result) => setOrders(result.items)).catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Orders could not be loaded.")).finally(() => setLoading(false)); };
  useEffect(load, [canRead, status]);
  const visibleOrders = useMemo(() => orders.filter((order) => (!customerType || customerType === "pharmacy") && isInRange(order.created_at, dateRange)), [customerType, dateRange, orders]);
  const renderAmount = (order: Order) => `${order.currency_code} ${Number(order.grand_total).toFixed(2)}`;
  const renderLines = (order: Order) => `${order.lines.length} ${t(order.lines.length === 1 ? "line" : "lines")}`;
  if (!canRead) return <PageFrame title="Orders" subtitle="Create and follow pharmacy supply orders." sectionLabel="Workspace"><EmptyState title="Access restricted" message="You do not have permission to view orders." /></PageFrame>;
  return <PageFrame title="Orders" subtitle="Create a commercial order, then move it through confirmation and stock allocation." sectionLabel="Workspace">
    <div className="ordersToolbar"><div className="ordersToolbarHeading"><span className="ordersToolbarIcon"><ClipboardList size={18} /></span><div><strong>{t("Order register")}</strong><span>{visibleOrders.length} {t("visible orders")}</span></div></div><form className="ordersFilters" onSubmit={(event) => { event.preventDefault(); load(); }}>
      <label className="ordersSearch"><Search size={16} /><span className="srOnly">{t("Search orders")}</span><input aria-label={t("Search orders")} placeholder={t("Search order or pharmacy")} value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      <label className="ordersFilter"><SlidersHorizontal size={15} /><span className="srOnly">{t("Filter order status")}</span><select aria-label={t("Filter order status")} value={status} onChange={(event) => setStatus(event.target.value as OrderStatus | "")}><option value="">{t("All statuses")}</option><option value="draft">{t("Draft")}</option><option value="submitted">{t("Submitted")}</option><option value="confirmed">{t("Confirmed")}</option><option value="cancelled">{t("Cancelled")}</option></select></label>
      <label className="ordersFilter"><span className="srOnly">{t("Customer type")}</span><select aria-label={t("Customer type")} value={customerType} onChange={(event) => setCustomerType(event.target.value)}><option value="">{t("All customers")}</option><option value="pharmacy">{t("Pharmacy")}</option></select></label>
      <label className="ordersFilter"><CalendarDays size={15} /><span className="srOnly">{t("Date")}</span><select aria-label={t("Date")} value={dateRange} onChange={(event) => setDateRange(event.target.value as DateRange)}><option value="">{t("Any date")}</option><option value="7">{t("Last 7 days")}</option><option value="30">{t("Last 30 days")}</option><option value="90">{t("Last 90 days")}</option></select></label><button className="secondaryButton ordersFilterSubmit" type="submit">{t("Apply")}</button>
    </form>{canManage ? <Link className="primaryButton ordersCreate" to="/app/orders/new"><Plus size={16} />{t("Create order")}</Link> : null}</div>
    {error ? <InlineError message={error} onRetry={load} /> : loading ? <LoadingBlock label="Loading orders" /> : visibleOrders.length ? <><section className="sectionBlock tablePanel orderPanel ordersDesktopTable"><div className="tableScroll"><table><thead><tr><th>{t("Order")}</th><th>{t("Customer")}</th><th>{t("Customer type")}</th><th>{t("Date")}</th><th>{t("Amount")}</th><th>{t("Status")}</th><th>{t("Fulfillment")}</th><th aria-label={t("Action")} /></tr></thead><tbody>{visibleOrders.map((order) => <tr key={order.id}><td><Link className="tableLink" to={`/app/orders/${order.id}`}><strong>{order.order_number}</strong></Link><span className="tableSubtext">{renderLines(order)}</span></td><td><strong>{order.pharmacy_name}</strong><span className="tableSubtext">{order.pharmacy_code}</span></td><td>{t("Pharmacy")}</td><td>{dateTime(order.created_at, language)}</td><td><strong>{renderAmount(order)}</strong></td><td><StatusBadge status={order.status} /></td><td><StatusBadge status={order.allocation_status} /></td><td><Link className="iconButton tableAction" aria-label={`${t("View order")} ${order.order_number}`} title={t("View order")} to={`/app/orders/${order.id}`}><ChevronRight size={17} /></Link></td></tr>)}</tbody></table></div></section><section className="ordersMobileList">{visibleOrders.map((order) => <Link className="ordersMobileCard" key={order.id} to={`/app/orders/${order.id}`}><div className="ordersMobileCardTop"><span><strong>{order.order_number}</strong><small>{dateTime(order.created_at, language)}</small></span><ChevronRight size={17} /></div><strong>{order.pharmacy_name}</strong><small>{t("Pharmacy")} · {renderLines(order)}</small><div className="ordersMobileMeta"><StatusBadge status={order.status} /><strong>{renderAmount(order)}</strong></div></Link>)}</section></> : <section className="sectionBlock"><EmptyState title={t("No orders found")} message={t("Adjust your filters or create an order if allowed.")} action={canManage ? <Link className="primaryButton emptyAction" to="/app/orders/new"><Plus size={16} />{t("Create first order")}</Link> : undefined} /></section>}
  </PageFrame>;
}
