import { useEffect, useState } from "react";
import { ArrowRight, Boxes, CalendarClock, Warehouse as WarehouseIcon } from "lucide-react";
import { Link } from "react-router-dom";

import { getInventoryMovements, getInventorySummary } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock } from "../../components/ui/Feedback";
import type { InventorySummary, StockMovement } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

const movementLabel = (value: string) => value.replaceAll("_", " ");

export function InventoryPage() {
  const { hasPermission } = useAuth();
  const [summary, setSummary] = useState<InventorySummary | null>(null);
  const [movements, setMovements] = useState<StockMovement[]>([]);
  const [error, setError] = useState("");
  const canRead = hasPermission("inventory.read");
  useEffect(() => {
    if (!canRead) return;
    Promise.all([getInventorySummary(), getInventoryMovements(1, 6)])
      .then(([nextSummary, nextMovements]) => { setSummary(nextSummary); setMovements(nextMovements.items); })
      .catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Inventory could not be loaded."));
  }, [canRead]);
  if (!canRead) return <PageFrame title="Inventory" subtitle="Control stock by warehouse, location, and batch." sectionLabel="Inventory"><EmptyState title="Access restricted" message="You do not have permission to view inventory." /></PageFrame>;
  if (error) return <PageFrame title="Inventory" subtitle="Control stock by warehouse, location, and batch." sectionLabel="Inventory"><InlineError message={error} onRetry={() => window.location.reload()} /></PageFrame>;
  if (!summary) return <PageFrame title="Inventory" subtitle="Control stock by warehouse, location, and batch." sectionLabel="Inventory"><LoadingBlock label="Loading inventory overview" /></PageFrame>;
  const cards = [
    { label: "Stocked products", value: summary.stocked_products, icon: Boxes, to: "/app/inventory/stock" },
    { label: "Units on hand", value: summary.total_units, icon: Boxes, to: "/app/inventory/stock" },
    { label: "Near expiry", value: summary.near_expiry_batches, icon: CalendarClock, to: "/app/inventory/batches?expiry_bucket=within_30_days" },
    { label: "Active warehouses", value: summary.warehouse_count, icon: WarehouseIcon, to: "/app/warehouses" },
  ];
  return <PageFrame title="Inventory" subtitle="A controlled view of stock, expiry, and warehouse operations." sectionLabel="Inventory">
    <div className="metricGrid inventoryMetrics">{cards.map(({ label, value, icon: Icon, to }) => <Link className="metricCard" to={to} key={label}><div className="metricCardTop"><span>{label}</span><Icon size={19} /></div><strong>{value}</strong><small>Open workspace view</small><ArrowRight className="metricArrow" size={17} /></Link>)}</div>
    <section className="sectionBlock inventoryQuickLinks"><div className="sectionHeader"><div><p className="eyebrow">Operations</p><h2>Move from signal to action</h2></div></div><div className="quickLinkGrid"><Link to="/app/inventory/stock"><Boxes size={18} /><span><strong>Stock control</strong><small>Review balances and record receipts or adjustments.</small></span><ArrowRight size={16} /></Link><Link to="/app/inventory/batches"><CalendarClock size={18} /><span><strong>Batch watch</strong><small>Sort by expiry and keep FEFO-ready visibility.</small></span><ArrowRight size={16} /></Link><Link to="/app/warehouses"><WarehouseIcon size={18} /><span><strong>Warehouses</strong><small>Manage storage sites and active stock locations.</small></span><ArrowRight size={16} /></Link></div></section>
    <section className="sectionBlock"><div className="sectionHeader"><div><p className="eyebrow">Ledger</p><h2>Recent movements</h2></div><Link className="quietLink" to="/app/inventory/stock">Open stock <ArrowRight size={15} /></Link></div>{movements.length ? <div className="activityList">{movements.map((movement) => <div className="activityRow" key={movement.id}><span className="activityIcon"><Boxes size={16} /></span><div><strong>{movementLabel(movement.movement_type)}</strong><span>{movement.quantity} units{movement.reference ? ` · ${movement.reference}` : ""}</span></div><time>{new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date(movement.occurred_at))}</time></div>)}</div> : <EmptyState title="No stock movements yet" message="Receipts, adjustments, and transfers will appear here." />}</section>
  </PageFrame>;
}
