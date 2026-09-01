import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { Banknote, Bell, Boxes, Building2, ChartNoAxesCombined, ChevronDown, ClipboardList, ClipboardPlus, DollarSign, FilePlus2, FlaskConical, LayoutDashboard, LogOut, Menu, PackageCheck, Pill, Route, Server, ShieldAlert, ShieldCheck, Stethoscope, Store, Truck, Users, X } from "lucide-react";

import { getNotificationUnreadCount, getTenant } from "../../api/admin";
import { useAuth } from "../../auth/AuthContext";
import { StatusBadge } from "../../components/ui/Feedback";
import type { Tenant } from "../../types/api";
import { useTheme } from "../theme/ThemeProvider";
import { LanguageSwitcher, useI18n } from "../../lib/i18n";

const primaryNavigation = [
  { label: "Dashboard", section: "Workspace", to: "/app/admin", icon: LayoutDashboard, end: true },
  { label: "Orders", section: "Workspace", to: "/app/orders", icon: ClipboardPlus },
  { label: "Customers", section: "Workspace", to: "/app/pharmacies", icon: Pill },
  { label: "Products", section: "Workspace", to: "/app/products", icon: Pill },
  { label: "Inventory", section: "Workspace", to: "/app/inventory", icon: Boxes },
  { label: "Purchasing", section: "Workspace", to: "/app/purchase-orders", icon: FilePlus2 },
  { label: "Deliveries", section: "Workspace", to: "/app/deliveries", icon: Truck },
  { label: "Finance", section: "Workspace", to: "/app/finance/receivables", icon: DollarSign },
  { label: "Quality", section: "Workspace", to: "/app/quality", icon: FlaskConical },
  { label: "Analytics", section: "Workspace", to: "/app/intelligence", icon: ChartNoAxesCombined },
];

const secondaryNavigation = [
  { label: "Marketplace", section: "Workspace", to: "/app/admin/marketplace", icon: Store },
  { label: "Notifications", section: "Workspace", to: "/app/notifications", icon: Bell },
  { label: "Fulfillment", section: "Operations", to: "/app/fulfillment", icon: ClipboardList },
  { label: "Vehicles", section: "Operations", to: "/app/vehicles", icon: Route },
  { label: "Warehouses", section: "Operations", to: "/app/warehouses", icon: Building2 },
  { label: "Medicine recalls", section: "Quality", to: "/app/quality/recalls", icon: ShieldAlert },
  { label: "Supplier returns", section: "Quality", to: "/app/quality/supplier-returns", icon: PackageCheck },
  { label: "Supplier claims", section: "Quality", to: "/app/quality/supplier-claims", icon: Banknote },
];

const administrationNavigation = [
  { label: "Organization", section: "Administration", to: "/app/admin/organization", icon: Building2 },
  { label: "Professional workspaces", section: "Administration", to: "/app/admin/professional", icon: Stethoscope },
  { label: "Users", section: "Administration", to: "/app/admin/users", icon: Users },
  { label: "Roles & permissions", section: "Administration", to: "/app/admin/roles", icon: ShieldCheck },
  { label: "Audit trail", section: "Administration", to: "/app/admin/audit", icon: ClipboardList },
  { label: "System status", section: "Administration", to: "/app/admin/system", icon: Server },
];

export function AppLayout() {
  const { user, logout, hasPermission } = useAuth();
  const { theme, setTheme } = useTheme();
  const { t } = useI18n();
  const location = useLocation();
  const [tenant, setTenant] = useState<Tenant | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [unreadNotifications, setUnreadNotifications] = useState(0);

  useEffect(() => { getTenant().then(setTenant).catch(() => undefined); }, []);
  useEffect(() => { if (!hasPermission("notifications.read")) return; const refresh = () => { getNotificationUnreadCount().then((result) => setUnreadNotifications(result.unread_count)).catch(() => undefined); }; refresh(); const interval = window.setInterval(refresh, 60000); return () => window.clearInterval(interval); }, [hasPermission]);
  useEffect(() => { setMobileOpen(false); setProfileOpen(false); }, [location.pathname]);

  const current = [...primaryNavigation, ...secondaryNavigation, ...administrationNavigation, { label: "Marketplace", section: "Workspace", to: "/app/admin/marketplace" }].find((item) => location.pathname === item.to || location.pathname.startsWith(`${item.to}/`)) || primaryNavigation[0];
  const initials = `${user?.first_name[0] || "P"}${user?.last_name[0] || "I"}`.toUpperCase();
  const visibleSecondaryNavigation = secondaryNavigation.filter(({ label }) => label !== "Medicine recalls" || hasPermission("quality.recall.read"));

  return <div className="workspace">
    {mobileOpen ? <button className="scrim" aria-label={t("Close navigation")} onClick={() => setMobileOpen(false)} /> : null}
    <aside className={`sidebar ${mobileOpen ? "sidebarOpen" : ""}`}>
      <div className="brand"><img className="brandWordmark" src="/medixos-logo-light.png" alt="MedixOS" /><button className="iconButton mobileClose" aria-label={t("Close navigation")} onClick={() => setMobileOpen(false)}><X size={19} /></button></div>
      <div className="workspaceLabel">{t("Workspace")}</div>
      <div className="tenantMini"><span className="tenantLogo"><Building2 size={17} /></span><div><strong>{tenant?.display_name || t("Your workspace")}</strong><span>{tenant?.country_code || t("Algeria")}</span></div></div>
      <nav className="sidebarNav" aria-label={t("Workspace")}><div className="navLabel">{t("Workspace")}</div>{primaryNavigation.map(({ label, to, icon: Icon, end }) => <NavLink key={to} to={to} end={end} className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Icon size={18} strokeWidth={1.8} /><span>{t(label)}</span></NavLink>)}<NavLink to="/app/notifications" className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Bell size={18} strokeWidth={1.8} /><span>{t("Notifications")}</span>{unreadNotifications ? <b className="notificationNavCount">{unreadNotifications > 99 ? "99+" : unreadNotifications}</b> : null}</NavLink>{visibleSecondaryNavigation.filter(({ label }) => label !== "Marketplace" && label !== "Notifications").length ? <><div className="navLabel navLabelSecondary">{t("Operations")}</div>{visibleSecondaryNavigation.filter(({ label }) => label !== "Marketplace" && label !== "Notifications").map(({ label, to, icon: Icon }) => <NavLink key={to} to={to} className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Icon size={18} strokeWidth={1.8} /><span>{t(label)}</span></NavLink>)}</> : null}<div className="navLabel navLabelSecondary">{t("Administration")}</div>{administrationNavigation.map(({ label, to, icon: Icon }) => label === "System status" && !hasPermission("tenant.read") ? null : <NavLink key={to} to={to} className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Icon size={18} strokeWidth={1.8} /><span>{t(label)}</span></NavLink>)}{hasPermission("marketplace.read") ? <NavLink to="/app/admin/marketplace" className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Store size={18} strokeWidth={1.8} /><span>{t("Marketplace")}</span></NavLink> : null}</nav>
      <div className="sidebarFooter"><div className="systemStatus"><span className="statusDot" />{t("All systems operational")}</div><label className="themeField sidebarTheme"><span>{t("Theme")}</span><select aria-label={t("Theme")} value={theme} onChange={(event) => setTheme(event.target.value as typeof theme)}><option value="system">{t("System")}</option><option value="light">{t("Light")}</option><option value="dark">{t("Dark")}</option></select></label><span className="versionLabel">Team demo · v0.1</span></div>
    </aside>
    <main className="mainArea">
      <header className="topbar"><button className="iconButton mobileMenu" aria-label={t("Open navigation")} onClick={() => setMobileOpen(true)}><Menu size={21} /></button><div className="breadcrumb"><span>{t(current.section)}</span><span className="breadcrumbDivider">/</span><strong>{t(current.label)}</strong></div><div className="topbarActions"><LanguageSwitcher />{hasPermission("notifications.read") ? <Link className="notificationBell" aria-label={t("Notifications")} title={t("Notifications")} to="/app/notifications"><Bell size={19} />{unreadNotifications ? <span>{unreadNotifications > 99 ? "99+" : unreadNotifications}</span> : null}</Link> : null}<div className="profileWrap"><button className="profileButton" aria-expanded={profileOpen} onClick={() => setProfileOpen((value) => !value)}><span className="avatar">{initials}</span><span className="profileText"><strong>{user?.first_name} {user?.last_name}</strong><small>{user?.email}</small></span><ChevronDown size={16} /></button>{profileOpen ? <div className="profileMenu"><div className="profileMenuIdentity"><strong>{user?.first_name} {user?.last_name}</strong><span>{user?.email}</span></div><button className="menuAction" onClick={() => void logout()}><LogOut size={16} />{t("Sign out")}</button></div> : null}</div></div></header>
      <div className="content"><Outlet /></div>
    </main>
  </div>;
}
