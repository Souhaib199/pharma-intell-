import { useEffect, useState } from "react";
import { ArrowLeft, Boxes, CalendarClock, FlaskConical } from "lucide-react";
import { Link, useParams } from "react-router-dom";

import { getBatch, getInventory, getInventoryMovements, getQualityBatch } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import type { Batch, InventoryItem, QualityBatchDetail, StockMovement } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

export function BatchDetailPage() {
  const { batchId } = useParams();
  const { hasPermission } = useAuth();
  const [batch, setBatch] = useState<Batch | null>(null);
  const [quality, setQuality] = useState<QualityBatchDetail | null>(null);
  const [balances, setBalances] = useState<InventoryItem[]>([]);
  const [movements, setMovements] = useState<StockMovement[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!batchId || !hasPermission("inventory.read")) return;
    const qualityRequest = hasPermission("quality.read") ? getQualityBatch(batchId) : Promise.resolve(null);
    Promise.all([
      getBatch(batchId),
      getInventory(1, 100, { batch_id: batchId }),
      getInventoryMovements(1, 20, { batch_id: batchId }),
      qualityRequest,
    ])
      .then(([nextBatch, nextBalances, nextMovements, nextQuality]) => {
        setBatch(nextBatch);
        setBalances(nextBalances.items);
        setMovements(nextMovements.items);
        setQuality(nextQuality);
      })
      .catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Batch could not be loaded."));
  }, [batchId, hasPermission]);

  if (!hasPermission("inventory.read")) return <PageFrame title="Batch" subtitle="Trace stock by lot." sectionLabel="Inventory"><EmptyState title="Access restricted" message="You do not have permission to view batches." /></PageFrame>;
  if (error) return <PageFrame title="Batch" subtitle="Trace stock by lot." sectionLabel="Inventory"><InlineError message={error} /></PageFrame>;
  if (!batch) return <PageFrame title="Batch" subtitle="Trace stock by lot." sectionLabel="Inventory"><LoadingBlock label="Loading batch" /></PageFrame>;

  return <PageFrame title={batch.batch_number} subtitle={`${batch.product_name} · ${batch.product_code}`} sectionLabel="Inventory">
    <div className="detailBackRow"><Link className="quietLink" to="/app/inventory/batches"><ArrowLeft size={15} />Back to batches</Link><div className="detailActions"><StatusBadge status={batch.expiry_bucket === "expired" ? "expired" : batch.status} />{quality ? <StatusBadge status={quality.quality_status} /> : null}</div></div>
    <div className="detailGrid"><section className="panel detailPanel"><div className="detailHero"><span className="detailIcon"><CalendarClock size={22} /></span><div><p className="eyebrow">Traceable batch</p><h2>{batch.product_name}</h2><p>{batch.batch_number} · expires {batch.expiry_date}</p></div></div><div className="detailSections"><DetailRow label="Physical units" value={String(batch.quantity)} /><DetailRow label="Expiry window" value={batch.expiry_days < 0 ? `${Math.abs(batch.expiry_days)} days overdue` : `${batch.expiry_days} days remaining`} /><DetailRow label="Supplier" value={batch.supplier_name || "Not recorded"} /><DetailRow label="Received" value={batch.received_date || "Not recorded"} /></div></section><aside className="panel detailAside"><p className="eyebrow">FEFO readiness</p><h2>{balances.length} location balance{balances.length === 1 ? "" : "s"}</h2><p>Only released, active, non-expired stock is eligible for sale and FEFO allocation.</p>{quality ? <Link className="quietLink detailAsideNote" to="/app/quality"><FlaskConical size={15} />Open quality workspace</Link> : null}</aside></div>
    {quality ? <QualityHistory quality={quality} /> : null}
    <section className="panel relationshipPanel"><div className="sectionHeader"><div><p className="eyebrow">Balances</p><h2>Storage locations</h2></div></div>{balances.length ? <div className="relationshipList">{balances.map((item) => <div className="relationshipRow" key={`${item.location_id}-${item.batch_id}`}><span className="relationshipIcon"><Boxes size={16} /></span><div><strong>{item.warehouse_name} · {item.location_name}</strong><span>{item.location_code} · {item.quantity} units</span></div><StatusBadge status={item.status} /></div>)}</div> : <EmptyState title="No balance rows" message="This batch has not been received into a storage location." />}<div className="inventoryMovementList">{movements.map((movement) => <div key={movement.id}><strong>{movement.movement_type.replaceAll("_", " ")}</strong><span>{movement.quantity} units · {new Date(movement.occurred_at).toLocaleString()}</span></div>)}</div></section>
  </PageFrame>;
}

function QualityHistory({ quality }: { quality: QualityBatchDetail }) {
  return <section className="panel relationshipPanel qualityHistoryPanel"><div className="sectionHeader"><div><p className="eyebrow">Quality history</p><h2>Inspection and certificate record</h2></div><StatusBadge status={quality.quality_status} /></div><div className="qualityFacts"><div><span>Inspection state</span><strong>{quality.inspection_status.replaceAll("_", " ")}</strong></div><div><span>Tests recorded</span><strong>{quality.inspection_count}</strong></div><div><span>Certificates</span><strong>{quality.certificate_count}</strong></div></div>{quality.inspections.length ? <div className="qualityInspectionList">{quality.inspections.map((inspection) => <div className="qualityInspectionRow" key={inspection.id}><div><strong>{inspection.test_type}</strong><small>{inspection.test_date}{inspection.laboratory_reference ? ` · ${inspection.laboratory_reference}` : ""}</small></div><StatusBadge status={inspection.status} /></div>)}</div> : <p className="qualityMuted">No inspection recorded yet. Use the quality workspace to start review and record a test.</p>}</section>;
}

function DetailRow({ label, value }: { label: string; value: string }) {
  return <div className="detailRow"><span>{label}</span><strong>{value}</strong></div>;
}
