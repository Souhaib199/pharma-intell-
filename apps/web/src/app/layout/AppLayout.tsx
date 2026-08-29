import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { Banknote, Bell, Boxes, Building2, CalendarClock, ChartNoAxesCombined, ChevronDown, ClipboardList, ClipboardPlus, DollarSign, FilePlus2, FlaskConical, LayoutDashboard, Link2, LogOut, Menu, PackageCheck, Pill, Route, Server, ShieldCheck, Stethoscope, Store, Truck, Users, Warehouse as WarehouseIcon, X, BriefcaseBusiness } from "lucide-react";

import { getNotificationUnreadCount, getTenant } from "../../api/admin";
import { useAuth } from "../../auth/AuthContext";
import { StatusBadge } from "../../components/ui/Feedback";
import type { Tenant } from "../../types/api";
import { useTheme } from "../theme/ThemeProvider";
import { LanguageSwitcher, useI18n } from "../../lib/i18n";

const navigation = [
  { label: "Overview", section: "Workspace", to: "/app/admin", icon: LayoutDashboard, end: true },
  { label: "Pharmacies", section: "Workspace", to: "/app/pharmacies", icon: Pill },
  { label: "Orders", section: "Workspace", to: "/app/orders", icon: ClipboardPlus },
  { label: "Fulfillment", section: "Workspace", to: "/app/fulfillment", icon: ClipboardList },
  { label: "Products", section: "Catalog", to: "/app/products", icon: Pill },
  { label: "Suppliers", section: "Catalog", to: "/app/suppliers", icon: Link2 },
  { label: "Pricing", section: "Catalog", to: "/app/pricing", icon: DollarSign },
  { label: "Inventory", section: "Inventory", to: "/app/inventory", icon: Boxes },
  { label: "Stock", section: "Inventory", to: "/app/inventory/stock", icon: Boxes },
  { label: "Batches", section: "Inventory", to: "/app/inventory/batches", icon: CalendarClock },
  { label: "Quality control", section: "Inventory", to: "/app/quality", icon: FlaskConical },
  { label: "Warehouses", section: "Inventory", to: "/app/warehouses", icon: WarehouseIcon },
  { label: "Deliveries", section: "Logistics", to: "/app/deliveries", icon: Truck },
  { label: "Vehicles", section: "Logistics", to: "/app/vehicles", icon: Route },
  { label: "Invoices", section: "Finance", to: "/app/invoices", icon: ClipboardList },
  { label: "Payments", section: "Finance", to: "/app/payments", icon: Banknote },
  { label: "Receivables", section: "Finance", to: "/app/receivables", icon: DollarSign },
  { label: "Purchase Orders", section: "Purchasing", to: "/app/purchase-orders", icon: FilePlus2 },
  { label: "Receiving", section: "Purchasing", to: "/app/receiving", icon: PackageCheck },
  { label: "Organization", section: "Administration", to: "/app/admin/organization", icon: Building2 },
  { label: "Professional workspaces", section: "Administration", to: "/app/admin/professional", icon: Stethoscope },
  { label: "Users", section: "Administration", to: "/app/admin/users", icon: Users },
  { label: "Roles & permissions", section: "Administration", to: "/app/admin/roles", icon: ShieldCheck },
  { label: "Audit trail", section: "Administration", to: "/app/admin/audit", icon: ClipboardList },
  { label: "Institutional operations", section: "Administration", to: "/app/admin/institutional-commercial", icon: BriefcaseBusiness },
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

  const current = [...navigation, { label: "Intelligence", section: "Workspace", to: "/app/intelligence" }, { label: "Notifications", section: "Workspace", to: "/app/notifications" }, { label: "Marketplace", section: "Administration", to: "/app/admin/marketplace" }].find((item) => location.pathname === item.to || location.pathname.startsWith(`${item.to}/`)) || navigation[0];
  const initials = `${user?.first_name[0] || "P"}${user?.last_name[0] || "I"}`.toUpperCase();

  return <div className="workspace">
    {mobileOpen ? <button className="scrim" aria-label={t("Close navigation")} onClick={() => setMobileOpen(false)} /> : null}
    <aside className={`sidebar ${mobileOpen ? "sidebarOpen" : ""}`}>
      <div className="brand"><span className="brandMark">PI</span><div><strong>Pharma</strong><span>Intelligence</span></div><button className="iconButton mobileClose" aria-label={t("Close navigation")} onClick={() => setMobileOpen(false)}><X size={19} /></button></div>
      <div className="workspaceLabel">{t("Workspace")}</div>
      <div className="tenantMini"><span className="tenantLogo"><Building2 size={17} /></span><div><strong>{tenant?.display_name || t("Your workspace")}</strong><span>{tenant?.country_code || t("Algeria")}</span></div></div>
      <nav className="sidebarNav" aria-label={t("Workspace")}><div className="navLabel">{t("Workspace")}</div>{navigation.slice(0, 4).map(({ label, to, icon: Icon, end }) => <NavLink key={to} to={to} end={end} className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Icon size={18} strokeWidth={1.8} /><span>{t(label)}</span></NavLink>)}<NavLink to="/app/intelligence" className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><ChartNoAxesCombined size={18} strokeWidth={1.8} /><span>{t("Intelligence")}</span></NavLink><NavLink to="/app/notifications" className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Bell size={18} strokeWidth={1.8} /><span>{t("Notifications")}</span>{unreadNotifications ? <b className="notificationNavCount">{unreadNotifications > 99 ? "99+" : unreadNotifications}</b> : null}</NavLink><div className="navLabel navLabelSecondary">{t("Catalog")}</div>{navigation.slice(4, 7).map(({ label, to, icon: Icon, end }) => <NavLink key={to} to={to} end={end} className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Icon size={18} strokeWidth={1.8} /><span>{t(label)}</span></NavLink>)}<div className="navLabel navLabelSecondary">{t("Inventory")}</div>{navigation.slice(7, 12).map(({ label, to, icon: Icon, end }) => <NavLink key={to} to={to} end={end} className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Icon size={18} strokeWidth={1.8} /><span>{t(label)}</span></NavLink>)}<div className="navLabel navLabelSecondary">{t("Logistics")}</div>{navigation.slice(12, 14).map(({ label, to, icon: Icon, end }) => <NavLink key={to} to={to} end={end} className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Icon size={18} strokeWidth={1.8} /><span>{t(label)}</span></NavLink>)}<div className="navLabel navLabelSecondary">{t("Finance")}</div>{navigation.slice(14, 17).map(({ label, to, icon: Icon, end }) => <NavLink key={to} to={to} end={end} className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Icon size={18} strokeWidth={1.8} /><span>{t(label)}</span></NavLink>)}<div className="navLabel navLabelSecondary">{t("Purchasing")}</div>{navigation.slice(17, 19).map(({ label, to, icon: Icon, end }) => <NavLink key={to} to={to} end={end} className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Icon size={18} strokeWidth={1.8} /><span>{t(label)}</span></NavLink>)}<div className="navLabel navLabelSecondary">{t("Administration")}</div>{navigation.slice(19).map(({ label, to, icon: Icon, end }) => <NavLink key={to} to={to} end={end} className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Icon size={18} strokeWidth={1.8} /><span>{t(label)}</span></NavLink>)}{hasPermission("marketplace.read") ? <NavLink to="/app/admin/marketplace" className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Store size={18} strokeWidth={1.8} /><span>{t("Marketplace")}</span></NavLink> : null}{hasPermission("tenant.read") ? <NavLink to="/app/admin/system" className={({ isActive }) => `navItem ${isActive ? "navItemActive" : ""}`}><Server size={18} strokeWidth={1.8} /><span>{t("System status")}</span></NavLink> : null}</nav>
      <div className="sidebarFooter"><div className="systemStatus"><span className="statusDot" />{t("All systems operational")}</div><label className="themeField sidebarTheme"><span>{t("Theme")}</span><select aria-label={t("Theme")} value={theme} onChange={(event) => setTheme(event.target.value as typeof theme)}><option value="system">{t("System")}</option><option value="light">{t("Light")}</option><option value="dark">{t("Dark")}</option></select></label><span className="versionLabel">Foundation v0.1</span></div>
    </aside>
    <main className="mainArea">
      <header className="topbar"><button className="iconButton mobileMenu" aria-label={t("Open navigation")} onClick={() => setMobileOpen(true)}><Menu size={21} /></button><div className="breadcrumb"><span>{t(current.section)}</span><span className="breadcrumbDivider">/</span><strong>{t(current.label)}</strong></div><div className="topbarActions"><LanguageSwitcher />{hasPermission("notifications.read") ? <Link className="notificationBell" aria-label={t("Notifications")} title={t("Notifications")} to="/app/notifications"><Bell size={19} />{unreadNotifications ? <span>{unreadNotifications > 99 ? "99+" : unreadNotifications}</span> : null}</Link> : null}<div className="profileWrap"><button className="profileButton" aria-expanded={profileOpen} onClick={() => setProfileOpen((value) => !value)}><span className="avatar">{initials}</span><span className="profileText"><strong>{user?.first_name} {user?.last_name}</strong><small>{user?.email}</small></span><ChevronDown size={16} /></button>{profileOpen ? <div className="profileMenu"><div className="profileMenuIdentity"><strong>{user?.first_name} {user?.last_name}</strong><span>{user?.email}</span></div><button className="menuAction" onClick={() => void logout()}><LogOut size={16} />{t("Sign out")}</button></div> : null}</div></div></header>
      <div className="content"><Outlet /></div>
    </main>
  </div>;
}
