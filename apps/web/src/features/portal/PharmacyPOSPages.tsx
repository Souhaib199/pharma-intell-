import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowRight, Minus, Plus, Printer, Search, X } from "lucide-react";
import { ApiClientError, getApiBaseUrl } from "../../api/client";
import { closePOSDay, createRetailSale, getClosingPreview, getPOSSummary, getRetailSale, getRetailSales, searchPOSProducts, updateRetailPrice, voidRetailSale, type POSProduct, type POSSummary, type RetailSale } from "../../api/pos";
import { getPharmacyProducts } from "../../api/portal";
import type { PharmacyProduct } from "../../types/api";
import { translateStatus, useI18n } from "../../lib/i18n";

const money = (value: string | number) => `${Number(value).toFixed(2)} DZD`;
const today = () => new Date().toISOString().slice(0, 10);

function ErrorMessage({ error }: { error: unknown }) {
  const { t } = useI18n();
  return error ? <div className="formError" role="alert">{error instanceof ApiClientError ? error.message : t("The POS request could not be completed.")}</div> : null;
}

function Heading({ title, detail }: { title: string; detail: string }) {
  const { t } = useI18n();
  return <header className="portalHeading"><div><p className="eyebrow">{t("Retail POS")}</p><h1>{t(title)}</h1><p>{t(detail)}</p></div></header>;
}

function usePOSSearch(term: string) {
  const [data, setData] = useState<POSProduct[]>([]);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    let live = true;
    const timer = window.setTimeout(() => { void searchPOSProducts(term).then((value) => live && setData(value)).catch((cause) => live && setError(cause)); }, 180);
    return () => { live = false; window.clearTimeout(timer); };
  }, [term]);
  return { data, error };
}

export function PharmacyPOSPage() {
  const { t } = useI18n();
  const [term, setTerm] = useState("");
  const [cart, setCart] = useState<Array<{ product: POSProduct; quantity: number }>>([]);
  const [method, setMethod] = useState("cash");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const navigate = useNavigate();
  const search = usePOSSearch(term);
  const total = useMemo(() => cart.reduce((sum, item) => sum + Number(item.product.retail_price) * item.quantity, 0), [cart]);
  function add(product: POSProduct) { setCart((items) => items.some((item) => item.product.id === product.id) ? items.map((item) => item.product.id === product.id ? { ...item, quantity: Math.min(item.quantity + 1, product.available_quantity) } : item) : [...items, { product, quantity: 1 }]); }
  async function checkout() { setBusy(true); setError(null); try { const sale = await createRetailSale(cart.map((item) => ({ product_id: item.product.id, quantity: item.quantity })), method, crypto.randomUUID()); navigate(`/portal/pos/sales/${sale.id}`); } catch (cause) { setError(cause); } finally { setBusy(false); } }
  return <div><Heading title="Retail counter" detail="Sell from this pharmacy's private, sellable stock. Prices are confirmed by the server at completion." /><div className="posLayout"><section><form className="portalSearch" onSubmit={(event) => event.preventDefault()}><Search size={18} /><input autoFocus aria-label={t("Search POS inventory")} placeholder={t("Scan barcode or search product")} value={term} onChange={(event) => setTerm(event.target.value)} /><button className="secondaryButton" type="button" onClick={() => setTerm("")} aria-label={t("Clear search")}><X size={16} /></button></form><ErrorMessage error={search.error} /><div className="posResults">{search.data.map((product) => <button className="posResult" key={product.id} type="button" onClick={() => add(product)}><span><strong>{product.name}</strong><small>{product.barcode_gtin || t("No barcode")} · {product.available_quantity} {product.stock_unit}{product.near_expiry ? ` · ${t("Near expiry")}` : ""}</small></span><strong>{money(product.retail_price)}</strong><Plus size={17} /></button>)}</div></section><aside className="portalPanel posCart"><div className="panelHeader"><div><p className="eyebrow">{t("Current sale")}</p><h2>{cart.length ? t(cart.length === 1 ? "1 product" : "{{count}} products", { count: cart.length }) : t("No items")}</h2></div><Link className="backLink" to="/portal/pos/sales">{t("Sales history")}</Link></div>{cart.length ? <div className="portalList">{cart.map((item) => <div className="posCartRow" key={item.product.id}><span><strong>{item.product.name}</strong><small>{money(item.product.retail_price)} {t("each")}</small></span><div className="quantityControl"><button type="button" aria-label={`${t("Decrease")} ${item.product.name}`} onClick={() => setCart((items) => items.flatMap((entry) => entry.product.id !== item.product.id ? [entry] : entry.quantity === 1 ? [] : [{ ...entry, quantity: entry.quantity - 1 }]))}><Minus size={14} /></button><span>{item.quantity}</span><button type="button" aria-label={`${t("Increase")} ${item.product.name}`} disabled={item.quantity >= item.product.available_quantity} onClick={() => add(item.product)}><Plus size={14} /></button></div></div>)}</div> : <p className="mutedText">{t("Add a product to begin. No stock is deducted until checkout.")}</p>}<div className="summaryLine totalLine"><span>{t("Total")}</span><strong>{money(total)}</strong></div><label className="fieldLabel" htmlFor="payment-method">{t("Payment")}</label><select id="payment-method" className="selectInput" value={method} onChange={(event) => setMethod(event.target.value)}><option value="cash">{t("Cash")}</option><option value="card">{t("Card")}</option><option value="other">{t("Other")}</option></select><ErrorMessage error={error} /><button className="primaryButton portalPrimary" disabled={!cart.length || busy} onClick={() => void checkout()}>{busy ? t("Completing...") : t("Complete sale")}<ArrowRight size={17} /></button></aside></div></div>;
}

export function PharmacyPOSSalesPage() {
  const { t } = useI18n();
  const [sales, setSales] = useState<RetailSale[]>([]);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => { void getRetailSales().then(setSales).catch(setError); }, []);
  return <div><Heading title="Sales history" detail="Completed and voided pharmacy-private retail sales." /><ErrorMessage error={error} /><div className="portalPanel portalTable">{sales.length ? sales.map((sale) => <Link className="portalListRow" key={sale.id} to={`/portal/pos/sales/${sale.id}`}><span><strong>{sale.sale_number}</strong><small>{new Date(sale.created_at).toLocaleString()} · {sale.lines.length} {t("lines")}</small></span><span className="listRowRight"><span className={`statusBadge status-${sale.status}`}>{translateStatus(sale.status, t)}</span><strong>{money(sale.total)}</strong></span></Link>) : <p className="mutedText">{t("No retail sales recorded yet.")}</p>}</div></div>;
}

export function PharmacyPOSSaleDetailPage() {
  const { t } = useI18n();
  const { saleId = "" } = useParams();
  const [sale, setSale] = useState<RetailSale | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { void getRetailSale(saleId).then(setSale).catch(setError); }, [saleId]);
  async function voidSale() { const reason = window.prompt(t("Reason for voiding this sale:")); if (!reason) return; setBusy(true); try { setSale(await voidRetailSale(saleId, reason)); } catch (cause) { setError(cause); } finally { setBusy(false); } }
  if (!sale) return <div><Heading title="Sale details" detail="Loading sale record." /><ErrorMessage error={error} /></div>;
  return <div><Link className="backLink" to="/portal/pos/sales">{t("Back to sales")}</Link><Heading title={sale.sale_number} detail={`${translateStatus(sale.status, t)} · ${new Date(sale.created_at).toLocaleString()}`} /><ErrorMessage error={error} /><section className="portalPanel"><div className="panelHeader"><h2>{t("Receipt")}</h2><div className="qualityActions"><button className="secondaryButton" type="button" onClick={() => window.open(`${getApiBaseUrl()}/api/v1/portal/pos/sales/${sale.id}/receipt`, "_blank")}><Printer size={16} /> {t("Print")}</button>{sale.status === "completed" ? <button className="secondaryButton" type="button" disabled={busy} onClick={() => void voidSale()}>{t("Void sale")}</button> : null}</div></div><div className="portalList">{sale.lines.map((line) => <div className="portalListRow" key={line.id}><span><strong>{line.product_name}</strong><small>{line.quantity} × {money(line.unit_price)}{Number(line.discount) > 0 ? ` · ${t("Discount")} ${money(line.discount)}` : ""}</small></span><strong>{money(line.line_total)}</strong></div>)}</div><div className="summaryLine"><span>{t("Total")}</span><strong>{money(sale.total)}</strong></div>{sale.void_reason ? <p className="mutedText">{t("Void reason")}: {sale.void_reason}</p> : null}</section></div>;
}

export function PharmacyPOSClosingPage() {
  const { t } = useI18n();
  const [businessDate, setBusinessDate] = useState(today());
  const [preview, setPreview] = useState<POSSummary | null>(null);
  const [actualCash, setActualCash] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [done, setDone] = useState(false);
  async function load() { setError(null); try { setPreview(await getClosingPreview(businessDate)); } catch (cause) { setError(cause); } }
  async function close() { try { await closePOSDay(businessDate, actualCash ? Number(actualCash) : null); setDone(true); } catch (cause) { setError(cause); } }
  useEffect(() => { void load(); }, [businessDate]);
  return <div><Heading title="Daily closing" detail="Review expected tender totals before closing one business date." /><section className="portalPanel posForm"><label className="fieldLabel" htmlFor="closing-date">{t("Business date")}</label><input id="closing-date" className="textInput" type="date" value={businessDate} onChange={(event) => setBusinessDate(event.target.value)} /><ErrorMessage error={error} />{preview ? <div className="portalMetricGrid"><div className="portalMetric"><span>{t("Sales")}</span><strong>{preview.sales_count}</strong></div><div className="portalMetric"><span>{t("Gross")}</span><strong>{money(preview.gross_sales)}</strong></div><div className="portalMetric"><span>{t("Cash expected")}</span><strong>{money(preview.cash_expected)}</strong></div><div className="portalMetric"><span>{t("Card recorded")}</span><strong>{money(preview.card_recorded)}</strong></div></div> : null}<label className="fieldLabel" htmlFor="actual-cash">{t("Actual cash")} <span>({t("optional")})</span></label><input id="actual-cash" className="textInput" type="number" min="0" step="0.01" value={actualCash} onChange={(event) => setActualCash(event.target.value)} /><button className="primaryButton" disabled={done} onClick={() => void close()}>{done ? t("Day closed") : t("Complete closing")}</button></section></div>;
}

export function PharmacyPOSReportsPage() {
  const { t } = useI18n();
  const [summary, setSummary] = useState<POSSummary | null>(null);
  const [date, setDate] = useState(today());
  const [error, setError] = useState<unknown>(null);
  useEffect(() => { void getPOSSummary(date).then(setSummary).catch(setError); }, [date]);
  return <div><Heading title="Retail reports" detail="Private pharmacy retail performance, separate from distributor wholesale finance." /><section className="portalPanel posForm"><label className="fieldLabel" htmlFor="report-date">{t("Business date")}</label><input id="report-date" className="textInput" type="date" value={date} onChange={(event) => setDate(event.target.value)} /><ErrorMessage error={error} />{summary ? <div className="portalMetricGrid"><div className="portalMetric"><span>{t("Sales")}</span><strong>{summary.sales_count}</strong></div><div className="portalMetric"><span>{t("Gross sales")}</span><strong>{money(summary.gross_sales)}</strong></div><div className="portalMetric"><span>{t("Discounts")}</span><strong>{money(summary.discounts)}</strong></div><div className="portalMetric"><span>{t("Voids")}</span><strong>{money(summary.voids)}</strong></div></div> : null}</section></div>;
}

export function PharmacyPOSSettingsPage() {
  const { t } = useI18n();
  const [products, setProducts] = useState<PharmacyProduct[]>([]);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => { void getPharmacyProducts().then(setProducts).catch(setError); }, []);
  async function save(product: PharmacyProduct, value: string) { try { await updateRetailPrice(product.id, Number(value)); } catch (cause) { setError(cause); } }
  return <div><Heading title="POS settings" detail="Manage pharmacy-private retail prices. Distributor wholesale prices are not changed here." /><ErrorMessage error={error} /><div className="portalPanel portalTable">{products.map((product) => <div className="portalListRow" key={product.id}><span><strong>{product.name}</strong><small>{product.stock_unit} · {t("Private pharmacy price")}</small></span><input className="textInput posPriceInput" aria-label={`${t("Retail price for")} ${product.name}`} type="number" min="0" step="0.01" defaultValue={product.retail_price == null ? "" : String(product.retail_price)} onBlur={(event) => void save(product, event.target.value)} /></div>)}</div></div>;
}
