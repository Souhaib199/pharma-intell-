import { useEffect, useState, type ReactNode } from "react";
import { ArrowUpRight, Boxes, CircleDollarSign, ClipboardCheck, PackageSearch, Pill, RefreshCw, Truck, Users } from "lucide-react";
import { Link } from "react-router-dom";

import { getIntelligenceFinance, getIntelligenceInventory, getIntelligenceOverview, getIntelligencePharmacies, getIntelligenceProducts, getIntelligenceQuality } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import { formatMoney } from "../../lib/format";
import { useI18n } from "../../lib/i18n";
import type { FinanceIntelligence, IntelligenceInventory, IntelligenceOverview, PharmacyPerformance, ProductPerformance, QualityIntelligence } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

const ranges = [["last_7_days", "Last 7 days"], ["last_30_days", "Last 30 days"], ["this_month", "This month"], ["previous_month", "Previous month"]] as const;
const money = (value: unknown, currency: string) => formatMoney(String(value ?? "0"), currency);
const errorMessage = (cause: unknown) => cause instanceof ApiClientError ? cause.message : "Intelligence could not be loaded.";

export function IntelligencePage() {
  const { hasPermission } = useAuth();
  const { t } = useI18n();
  const canRead = hasPermission("intelligence.read");
  const [range, setRange] = useState("last_30_days");
  const [overview, setOverview] = useState<IntelligenceOverview | null>(null);
  const [inventory, setInventory] = useState<IntelligenceInventory | null>(null);
  const [finance, setFinance] = useState<FinanceIntelligence | null>(null);
  const [quality, setQuality] = useState<QualityIntelligence | null>(null);
  const [products, setProducts] = useState<ProductPerformance[]>([]);
  const [pharmacies, setPharmacies] = useState<PharmacyPerformance[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true); setError("");
    try {
      const [nextOverview, nextInventory, nextFinance, nextQuality, nextProducts, nextPharmacies] = await Promise.all([
        getIntelligenceOverview(range), getIntelligenceInventory(range), getIntelligenceFinance(range),
        getIntelligenceQuality(range), getIntelligenceProducts(range), getIntelligencePharmacies(range),
      ]);
      setOverview(nextOverview); setInventory(nextInventory); setFinance(nextFinance); setQuality(nextQuality);
      setProducts(nextProducts); setPharmacies(nextPharmacies);
    } catch (cause) { setError(errorMessage(cause)); } finally { setLoading(false); }
  };
  useEffect(() => { if (canRead) void load(); }, [canRead, range]);

  if (!canRead) return <PageFrame title="Management intelligence" subtitle="Server-authoritative operational insight." sectionLabel="Intelligence"><EmptyState title="Access restricted" message="You do not have permission to view management intelligence." /></PageFrame>;
  if (loading && !overview) return <PageFrame title="Management intelligence" subtitle="Read-only insight from your operational records." sectionLabel="Intelligence"><LoadingBlock label="Loading intelligence" /></PageFrame>;
  if (error && !overview) return <PageFrame title="Management intelligence" subtitle="Read-only insight from your operational records." sectionLabel="Intelligence"><InlineError message={error} onRetry={() => void load()} /></PageFrame>;
  if (!overview || !inventory || !finance || !quality) return null;

  const currency = overview.currency_code;
  const cards = [
    ["Confirmed orders", overview.orders.confirmed, `${money(overview.commercial.confirmed_order_value, currency)} ${t("confirmed value")}`, ClipboardCheck],
    ["Active pharmacies", overview.customers.active_pharmacies, `${overview.customers.ordering_pharmacies} ${t("ordered in range")}`, Users],
    ["Sellable units", inventory.totals.sellable_units, `${inventory.totals.quarantined_units} ${t("quarantined")}`, Boxes],
    ["Outstanding", finance.outstanding_receivables, `${money(finance.overdue_receivables, currency)} ${t("overdue")}`, CircleDollarSign],
  ] as const;
  return <PageFrame title="Management intelligence" subtitle="A grounded view of activity, stock, quality, and cash for this workspace." sectionLabel="Intelligence">
    <div className="intelligenceToolbar"><div><p className="eyebrow">{t("Decision window")}</p><strong>{overview.date_range.start} to {overview.date_range.end}</strong></div><div className="intelligenceToolbarActions"><select className="selectInput" aria-label={t("Date range")} value={range} onChange={(event) => setRange(event.target.value)}>{ranges.map(([value, label]) => <option value={value} key={value}>{t(label)}</option>)}</select><button type="button" className="iconButton" aria-label={t("Refresh intelligence")} title={t("Refresh intelligence")} onClick={() => void load()} disabled={loading}><RefreshCw size={17} /></button></div></div>
    {error ? <InlineError message={error} onRetry={() => void load()} /> : null}
    <section className="metricGrid intelligenceMetrics">{cards.map(([label, value, note, Icon]) => <div className="metricCard" key={label}><div className="metricCardTop"><span>{t(label)}</span><Icon size={18} /></div><strong>{typeof value === "number" ? value.toLocaleString() : money(value, currency)}</strong><small>{note}</small></div>)}</section>
    <div className="intelligenceGrid"><section className="panel intelligencePanel"><PanelHeading icon={<ClipboardCheck size={17} />} title="Order activity" /><div className="intelligenceRows">{Object.entries(overview.orders).map(([key, value]) => <MetricRow key={key} label={key.replaceAll("_", " ")} value={value.toLocaleString()} />)}</div><div className="intelligenceCallout"><span>{t("Average confirmed order")}</span><strong>{money(overview.commercial.average_order_value, currency)}</strong></div></section><section className="panel intelligencePanel"><PanelHeading icon={<Boxes size={17} />} title="Inventory health" /><div className="intelligenceRows">{Object.entries(inventory.totals).map(([key, value]) => <MetricRow key={key} label={key.replaceAll("_", " ")} value={value.toLocaleString()} />)}</div><div className="intelligenceCallout"><span>{t("Expiry attention")}</span><strong>{inventory.expiry.within_90_days} {t("batches within 90 days")}</strong></div></section><section className="panel intelligencePanel"><PanelHeading icon={<CircleDollarSign size={17} />} title="Finance" /><div className="intelligenceRows"><MetricRow label="Issued invoice value" value={money(finance.issued_invoice_value, currency)} /><MetricRow label="Payments received" value={money(finance.payments_received, currency)} /><MetricRow label="Overdue receivables" value={money(finance.overdue_receivables, currency)} /></div><div className="intelligenceCallout"><span>{t("Outstanding receivables")}</span><strong>{money(finance.outstanding_receivables, currency)}</strong></div></section><section className="panel intelligencePanel"><PanelHeading icon={<ClipboardCheck size={17} />} title="Quality attention" /><div className="intelligenceRows">{Object.entries(quality.current_states).map(([key, value]) => <MetricRow key={key} label={key.replaceAll("_", " ")} value={value.toLocaleString()} />)}</div><div className="intelligenceCallout"><span>{t("Pending completion")}</span><strong>{quality.missing_completion}</strong></div></section></div>
    <section className="intelligenceSplit"><section className="panel intelligencePanel"><PanelHeading icon={<Pill size={17} />} title="Top products" link="/app/products" />{products.length ? <div className="intelligenceList">{products.slice(0, 5).map((item) => <div className="intelligenceListRow" key={item.product_id}><div><strong>{item.product_name}</strong><small>{item.product_code} · {item.quantity_ordered} {t("units ordered")}</small></div><strong>{money(item.confirmed_order_value, currency)}</strong></div>)}</div> : <EmptyState title="No confirmed product activity" message="Products will appear when confirmed orders exist in the selected range." />}</section><section className="panel intelligencePanel"><PanelHeading icon={<Users size={17} />} title="Top pharmacies" link="/app/pharmacies" />{pharmacies.length ? <div className="intelligenceList">{pharmacies.slice(0, 5).map((item) => <div className="intelligenceListRow" key={item.pharmacy_id}><div><strong>{item.pharmacy_name}</strong><small>{item.pharmacy_code} · {item.confirmed_orders} {t("confirmed orders")}</small></div><strong>{money(item.confirmed_order_value, currency)}</strong></div>)}</div> : <EmptyState title="No confirmed pharmacy activity" message="Pharmacies will appear when confirmed orders exist in the selected range." />}</section></section>
    <section className="intelligenceFooter"><span><PackageSearch size={16} />{inventory.out_of_stock_products.length} {t("active products currently out of stock")}</span><span><Truck size={16} />{overview.logistics.dispatched_deliveries} {t("deliveries dispatched")}</span><span><ArrowUpRight size={16} />{t("No forecasts or inferred revenue are shown")}</span></section>
  </PageFrame>;
}

export function PanelHeading({ icon, title, link }: { icon: ReactNode; title: string; link?: string }) { const { t } = useI18n(); return <div className="panelHeading"><div className="panelHeadingWithIcon">{icon}<h2>{t(title)}</h2></div>{link ? <Link className="quietLink" to={link}>{t("Open")} <ArrowUpRight size={14} /></Link> : null}</div>; }
function MetricRow({ label, value }: { label: string; value: string }) { const { t } = useI18n(); return <div className="intelligenceMetricRow"><span>{t(label)}</span><strong>{value}</strong></div>; }
