import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { Bell, ClipboardList, FileText, LogOut, Menu, PackageSearch, ShoppingCart, UserRound, X } from "lucide-react";
import { usePortalAuth } from "../../auth/PortalAuthContext";
import type { PortalCatalogItem } from "../../types/api";

export type CartItem = { product: PortalCatalogItem; quantity: number };
export function PortalCartProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<CartItem[]>([]);
  return <CartContext.Provider value={{ items, add: (product) => setItems((current) => { const found = current.find((item) => item.product.id === product.id); return found ? current.map((item) => item.product.id === product.id ? { ...item, quantity: Math.min(item.quantity + 1, product.availability) } : item) : [...current, { product, quantity: 1 }]; }), update: (id, quantity) => setItems((current) => quantity > 0 ? current.map((item) => item.product.id === id ? { ...item, quantity } : item) : current.filter((item) => item.product.id !== id)), clear: () => setItems([]) }}>{children}</CartContext.Provider>;
}
type CartContextValue = { items: CartItem[]; add: (product: PortalCatalogItem) => void; update: (id: string, quantity: number) => void; clear: () => void };
const CartContext = createContext<CartContextValue | null>(null);
export function usePortalCart() { const value = useContext(CartContext); if (!value) throw new Error("usePortalCart must be used inside PortalCartProvider"); return value; }

const navigation = [
  ["Home", "/portal", PackageSearch], ["Catalog", "/portal/catalog", PackageSearch], ["Orders", "/portal/orders", ClipboardList], ["Deliveries", "/portal/deliveries", ShoppingCart], ["Invoices", "/portal/invoices", FileText], ["Notifications", "/portal/notifications", Bell], ["Account", "/portal/account", UserRound],
] as const;
export function PortalLayout() {
  const { user, logout } = usePortalAuth(); const [open, setOpen] = useState(false); const location = useLocation();
  useEffect(() => setOpen(false), [location.pathname]);
  return <div className="portalWorkspace"><header className="portalTopbar"><button className="portalMenuButton" aria-label="Open portal navigation" onClick={() => setOpen(true)}><Menu size={21} /></button><Link className="portalBrand" to="/portal"><span className="portalBrandMark">PI</span><span><strong>Pharma Intelligence</strong><small>Pharmacy portal</small></span></Link><div className="portalHeaderRight"><Link className="portalCartLink" to="/portal/cart" aria-label="Open cart"><ShoppingCart size={19} /><span>{usePortalCart().items.reduce((total, item) => total + item.quantity, 0)}</span></Link><span className="portalUserChip">{user?.pharmacy_name}</span><button className="portalSignout" onClick={() => void logout()} aria-label="Sign out"><LogOut size={18} /></button></div></header><div className={`portalBody ${open ? "portalNavOpen" : ""}`}>{open ? <button className="portalScrim" aria-label="Close portal navigation" onClick={() => setOpen(false)} /> : null}<aside className="portalNav"><div className="portalNavHeader"><span>Workspace</span><button className="portalNavClose" aria-label="Close portal navigation" onClick={() => setOpen(false)}><X size={18} /></button></div><div className="portalPharmacy"><span className="portalPharmacyIcon">{user?.pharmacy_name.slice(0, 1) || "P"}</span><div><strong>{user?.pharmacy_name}</strong><small>{user?.customer_code}</small></div></div><nav>{navigation.map(([label, to, Icon]) => <NavLink key={to} to={to} end={to === "/portal"} className={({ isActive }) => `portalNavItem ${isActive ? "active" : ""}`}><Icon size={18} /><span>{label}</span></NavLink>)}</nav><div className="portalNavFooter">Secure customer workspace<br /><small>Access is limited to your pharmacy</small></div></aside><main className="portalMain"><Outlet /></main></div></div>;
}
