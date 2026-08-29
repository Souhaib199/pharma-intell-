import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { ArrowUpRight, Building2, ClipboardList, ShieldCheck, Users } from "lucide-react";
import { Link } from "react-router-dom";

import { getAuditEvents, getRoles, getTenant, getUsers } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import { useI18n } from "../../lib/i18n";
import type { AuditEvent, Role, Tenant, User } from "../../types/api";

const dateTime = (value: string) => new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
const actionLabel = (value: string) => { const label = value.replaceAll(".", " ").replaceAll("_", " "); return label.charAt(0).toUpperCase() + label.slice(1); };

export function OverviewPage() {
  const { user } = useAuth();
  const [data, setData] = useState<{ tenant: Tenant; users: User[]; roles: Role[]; audits: AuditEvent[] } | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { Promise.all([getTenant(), getUsers(1, 100), getRoles(), getAuditEvents(1, 5)]).then(([tenant, users, roles, audits]) => setData({ tenant, users: users.items, roles: roles.items, audits: audits.items })).catch((cause) => setError(cause instanceof ApiClientError ? cause.message : "Overview could not be loaded.")); }, []);
  if (error) return <PageFrame title="Overview" subtitle="A clear view of your workspace administration."><InlineError message={error} onRetry={() => window.location.reload()} /></PageFrame>;
  if (!data) return <PageFrame title="Overview" subtitle="A clear view of your workspace administration."><LoadingBlock label="Loading workspace overview" /></PageFrame>;
  const activeUsers = data.users.filter((entry) => entry.status === "active").length;
  const cards = [{ label: "Workspace", value: data.tenant.display_name, note: `${data.tenant.country_code} · ${data.tenant.default_currency_code}`, icon: Building2, to: "/app/admin/organization" }, { label: "Team members", value: String(data.users.length), note: `${activeUsers} active`, icon: Users, to: "/app/admin/users" }, { label: "Access roles", value: String(data.roles.length), note: `${data.roles.filter((entry) => entry.status === "active").length} active`, icon: ShieldCheck, to: "/app/admin/roles" }, { label: "Audit events", value: "Recent", note: "Accountable administration", icon: ClipboardList, to: "/app/admin/audit" }];
  return <PageFrame title={`Good morning, ${user?.first_name || "there"}.`} subtitle="Keep your workspace, access, and administration in view."><div className="metricGrid">{cards.map(({ label, value, note, icon: Icon, to }) => <Link className="metricCard" to={to} key={label}><div className="metricCardTop"><span>{label}</span><Icon size={19} /></div><strong>{value}</strong><small>{note}</small><ArrowUpRight className="metricArrow" size={17} /></Link>)}</div><section className="sectionBlock"><div className="sectionHeader"><div><p className="eyebrow">Security activity</p><h2>Recent administration</h2></div><Link className="quietLink" to="/app/admin/audit">View audit trail <ArrowUpRight size={15} /></Link></div>{data.audits.length ? <div className="activityList">{data.audits.map((event) => <div className="activityRow" key={event.id}><span className="activityIcon"><ClipboardList size={16} /></span><div><strong>{actionLabel(event.action_code)}</strong><span>{event.target_type} · {event.target_id ? event.target_id.slice(0, 8) : "workspace"}</span></div><time>{dateTime(event.occurred_at)}</time></div>)}</div> : <EmptyState title="No administration events yet" message="Changes made in this workspace will appear here." />}</section><section className="callout"><div><p className="eyebrow">Built for accountable growth</p><h2>Your administration foundation is ready.</h2><p>Manage access deliberately today, with the distribution workflows to follow.</p></div><StatusBadge status="active" /></section></PageFrame>;
}

export function PageFrame({ title, subtitle, sectionLabel = "Administration", children }: { title: string; subtitle: string; sectionLabel?: string; children: ReactNode }) {
  const { t } = useI18n();
  return <div className="pageFrame"><div className="pageIntro"><p className="eyebrow">{t(sectionLabel)}</p><h1>{t(title)}</h1><p>{t(subtitle)}</p></div>{children}</div>;
}
