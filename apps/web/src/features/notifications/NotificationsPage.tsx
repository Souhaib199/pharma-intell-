import { useEffect, useState } from "react";
import { Bell, Check, ExternalLink } from "lucide-react";

import { getNotifications, markAllNotificationsRead, markNotificationRead } from "../../api/admin";
import { ApiClientError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, InlineError, LoadingBlock, StatusBadge } from "../../components/ui/Feedback";
import { useI18n } from "../../lib/i18n";
import type { Notification } from "../../types/api";
import { PageFrame } from "../admin/OverviewPage";

const errorMessage = (cause: unknown) => cause instanceof ApiClientError ? cause.message : "Notifications could not be loaded.";
const entityPath = (item: Notification) => item.entity_type === "batch" ? "/app/quality" : item.entity_type === "order" ? "/app/orders" : item.entity_type === "finance" ? "/app/receivables" : null;

export function NotificationsPage() {
  const { hasPermission } = useAuth();
  const { language, t } = useI18n();
  const canRead = hasPermission("notifications.read");
  const canManage = hasPermission("notifications.manage");
  const [items, setItems] = useState<Notification[]>([]);
  const [unread, setUnread] = useState(0);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const load = async () => { setLoading(true); setError(""); try { const result = await getNotifications(1, 100, unreadOnly); setItems(result.items); setUnread(result.unread_count); } catch (cause) { setError(errorMessage(cause)); } finally { setLoading(false); } };
  useEffect(() => { if (canRead) void load(); }, [canRead, unreadOnly]);
  const markRead = async (id: string) => { try { const result = await markNotificationRead(id); setUnread(result.unread_count); setItems((current) => current.map((item) => item.id === id ? { ...item, read_at: new Date().toISOString() } : item)); } catch (cause) { setError(errorMessage(cause)); } };
  const markAll = async () => { try { await markAllNotificationsRead(); setUnread(0); setItems((current) => current.map((item) => ({ ...item, read_at: item.read_at || new Date().toISOString() }))); } catch (cause) { setError(errorMessage(cause)); } };
  if (!canRead) return <PageFrame title="Notifications" subtitle="Operational attention from your workspace." sectionLabel="Workspace"><EmptyState title="Access restricted" message="You do not have permission to view notifications." /></PageFrame>;
  return <PageFrame title="Notifications" subtitle="Operational attention from your workspace, filtered by your permissions." sectionLabel="Workspace"><div className="notificationToolbar"><div className="notificationCount"><Bell size={18} aria-hidden="true" /><strong>{unread} {t("unread")}</strong></div><div><button type="button" className={`filterChip ${!unreadOnly ? "filterChipActive" : ""}`} aria-pressed={!unreadOnly} onClick={() => setUnreadOnly(false)}>{t("All")}</button><button type="button" className={`filterChip ${unreadOnly ? "filterChipActive" : ""}`} aria-pressed={unreadOnly} onClick={() => setUnreadOnly(true)}>{t("Unread")}</button>{canManage && unread ? <button type="button" className="secondaryButton compactButton" onClick={() => void markAll()}><Check size={15} />{t("Mark all read")}</button> : null}</div></div>{error ? <InlineError message={error} onRetry={() => void load()} /> : null}{loading ? <LoadingBlock label="Loading notifications" /> : items.length === 0 ? <EmptyState title={unreadOnly ? "Nothing unread" : "No notifications yet"} message="Important operational events will appear here when they are generated." /> : <section className="panel notificationList" aria-label={t("Notifications")}>{items.map((item) => <article className={`notificationRow ${item.read_at ? "notificationRead" : ""}`} key={item.id}><span className={`notificationIcon notification-${item.severity}`} aria-hidden="true"><Bell size={16} /></span><div className="notificationBody"><div className="notificationTop"><strong>{item.title}</strong><StatusBadge status={item.severity} /></div><p>{item.message}</p><small>{new Intl.DateTimeFormat(language === "fr" ? "fr-FR" : undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(item.created_at))}</small></div><div className="notificationActions">{!item.read_at && canManage ? <button type="button" className="iconButton" aria-label={t("Mark as read")} title={t("Mark as read")} onClick={() => void markRead(item.id)}><Check size={16} /></button> : null}{entityPath(item) ? <a className="iconButton" aria-label={t("Open related record")} title={t("Open related record")} href={entityPath(item) || "#"}><ExternalLink size={16} /></a> : null}</div></article>)}</section>}</PageFrame>;
}
