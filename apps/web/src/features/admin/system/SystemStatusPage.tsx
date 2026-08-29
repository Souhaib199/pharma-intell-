import { useEffect, useState } from "react";
import { Activity, Database, FileKey2, Mail, RefreshCw, Server } from "lucide-react";

import { getSystemStatus, type SystemStatus } from "../../../api/admin";
import { ApiClientError } from "../../../api/client";
import { useAuth } from "../../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../../components/ui/Feedback";
import { PageFrame } from "../OverviewPage";

export function SystemStatusPage() {
  const { hasPermission } = useAuth();
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const load = () => { setLoading(true); setError(""); getSystemStatus().then(setStatus).catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "System status could not be loaded.")).finally(() => setLoading(false)); };
  useEffect(() => { if (hasPermission("tenant.read")) load(); else setLoading(false); }, [hasPermission]);
  if (!hasPermission("tenant.read")) return <PageFrame title="System status" subtitle="Operational details are restricted to authorized workspace administrators."><EmptyState title="Access restricted" message="You do not have permission to view system status." /></PageFrame>;
  if (loading && !status) return <PageFrame title="System status" subtitle="Dependency and deployment health for this workspace."><LoadingBlock label="Loading system status" /></PageFrame>;
  if (error && !status) return <PageFrame title="System status" subtitle="Dependency and deployment health for this workspace."><InlineError message={error} onRetry={load} /></PageFrame>;
  if (!status) return null;
  const checks = [{ label: "Database", value: status.database, icon: Database }, { label: "Redis / Valkey", value: status.redis, icon: Server }, { label: "Email provider", value: `${status.email_provider}${status.email_configured ? " · configured" : " · disabled"}`, icon: Mail }, { label: "Document storage", value: status.document_storage, icon: FileKey2 }];
  return <PageFrame title="System status" subtitle="Dependency and deployment health for this workspace."><div className="metricGrid">{checks.map(({ label, value, icon: Icon }) => <div className="metricCard" key={label}><div className="metricCardTop"><span>{label}</span><Icon size={19} /></div><strong><StatusBadge status={value === "ok" || value.includes("configured") ? "active" : "pending"} /></strong><small>{value}</small></div>)}</div><section className="sectionBlock"><div className="sectionHeader"><div><p className="eyebrow">Runtime</p><h2><Activity size={18} /> {status.service}</h2></div><button className="secondaryButton" onClick={load} disabled={loading}><RefreshCw size={16} />Refresh</button></div><div className="infoRows"><div><span>Environment</span><strong>{status.environment}</strong></div><div><span>Migration head</span><strong className="monoText">{status.migration_head}</strong></div></div></section></PageFrame>;
}
