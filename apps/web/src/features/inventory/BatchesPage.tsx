import { useEffect, useState } from "react";
import { ArrowRight, CalendarClock, Search } from "lucide-react";
import { Link } from "react-router-dom";

import { getBatches } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import type { Batch, ExpiryBucket } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

const buckets: Array<[ExpiryBucket | "", string]> = [["", "All expiry windows"], ["expired", "Expired"], ["within_30_days", "Within 30 days"], ["within_60_days", "31-60 days"], ["within_90_days", "61-90 days"], ["over_90_days", "Over 90 days"]];

export function BatchesPage() {
  const { hasPermission } = useAuth();
  const [items, setItems] = useState<Batch[]>([]); const [search, setSearch] = useState(""); const [bucket, setBucket] = useState<ExpiryBucket | "">(""); const [loading, setLoading] = useState(true); const [error, setError] = useState("");
  const canRead = hasPermission("inventory.read");
  function load() { setLoading(true); setError(""); getBatches(1, 100, { search, expiry_bucket: bucket }).then((result) => setItems(result.items)).catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Batches could not be loaded.")).finally(() => setLoading(false)); }
  useEffect(() => { if (canRead) load(); }, [canRead, search, bucket]);
  if (!canRead) return <PageFrame title="Batches" subtitle="Track lot identity and expiry readiness." sectionLabel="Inventory"><EmptyState title="Access restricted" message="You do not have permission to view batches." /></PageFrame>;
  return <PageFrame title="Batches" subtitle="Expiry-first visibility for every received lot." sectionLabel="Inventory"><div className="toolbar inventoryToolbar"><div className="toolbarIntro"><CalendarClock size={17} /><strong>{items.length} visible batches</strong></div><div className="searchWrap"><Search size={17} /><input aria-label="Search batches" placeholder="Search batch, product, or code" value={search} onChange={(event) => setSearch(event.target.value)} /></div><select className="selectInput" aria-label="Filter batches by expiry" value={bucket} onChange={(event) => setBucket(event.target.value as ExpiryBucket | "")}>{buckets.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></div><section className="panel tablePanel inventoryPanel">{error ? <InlineError message={error} onRetry={load} /> : loading ? <LoadingBlock label="Loading batches" /> : items.length === 0 ? <EmptyState title="No batches found" message="Received stock will create traceable batches here." /> : <div className="tableScroll"><table><thead><tr><th>Batch</th><th>Product</th><th>Expiry</th><th>Units</th><th>Status</th><th className="alignRight">Open</th></tr></thead><tbody>{items.map((batch) => <tr key={batch.id}><td><strong>{batch.batch_number}</strong><span className="tableSubtext monoText">{batch.id.slice(0, 8)}</span></td><td><strong>{batch.product_name}</strong><span className="tableSubtext monoText">{batch.product_code}</span></td><td><span className={batch.expiry_days <= 30 ? "expiryWarning" : ""}>{batch.expiry_date}</span><span className="tableSubtext">{batch.expiry_days < 0 ? `${Math.abs(batch.expiry_days)} days overdue` : `${batch.expiry_days} days remaining`}</span></td><td>{batch.quantity}</td><td><StatusBadge status={batch.expiry_bucket === "expired" ? "expired" : batch.status} /></td><td className="alignRight"><Link className="iconButton" aria-label={`Open batch ${batch.batch_number}`} title="Open batch" to={`/app/inventory/batches/${batch.id}`}><ArrowRight size={17} /></Link></td></tr>)}</tbody></table></div>}</section></PageFrame>;
}
