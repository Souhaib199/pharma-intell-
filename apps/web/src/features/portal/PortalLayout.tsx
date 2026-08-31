import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { Bell, ClipboardList, FileText, KeyRound, LogOut, Menu, PackageSearch, ScanLine, Settings2, ShoppingCart, Store, UserRound, X } from "lucide-react";
import { usePortalAuth } from "../../auth/PortalAuthContext";
import { getPortalCatalog } from "../../api/portal";
import type { PortalCatalogItem, PortalReorderItem } from "../../types/api";
import { LanguageSwitcher, useI18n } from "../../lib/i18n";

export type CartItem = { product: PortalCatalogItem; quantity: number };
export function PortalCartProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<CartItem[]>([]);
  const [hydrated, setHydrated] = useState(false);
  useEffect(() => {
    let live = true;
    try {
      const saved = JSON.parse(localStorage.getItem("pharma-portal-cart") || "[]") as Array<{ productId: string; quantity: number }>;
      if (saved.length) {
        void getPortalCatalog(1, 100).then((catalog) => {
          if (!live) return;
          setItems(saved.flatMap((entry) => {
            const product = catalog.items.find((item) => item.id === entry.productId);
            if (!product || product.availability < 1) return [];
            return [{ product, quantity: Math.min(Math.max(1, entry.quantity), product.availability) }];
          }));
          setHydrated(true);
        }).catch(() => undefined);
      } else setHydrated(true);
    } catch {
      localStorage.removeItem("pharma-portal-cart");
      setHydrated(true);
    }
    return () => { live = false; };
  }, []);
  useEffect(() => {
    if (hydrated) localStorage.setItem("pharma-portal-cart", JSON.stringify(items.map((item) => ({ productId: item.product.id, quantity: item.quantity }))));
  }, [hydrated, items]);
  const value: CartContextValue = {
    items,
    add: (product) => setItems((current) => {
      const found = current.find((item) => item.product.id === product.id);
      return found
        ? current.map((item) => item.product.id === product.id
          ? { ...item, product, quantity: Math.min(item.quantity + 1, product.availability) }
          : item)
        : [...current, { product, quantity: 1 }];
    }),
    update: (id, quantity) => setItems((current) => quantity > 0
      ? current.map((item) => item.product.id === id ? { ...item, quantity } : item)
      : current.filter((item) => item.product.id !== id)),
    addReorder: (item) => setItems((current) => {
      const product: PortalCatalogItem = {
        id: item.product_id, product_code: item.product_code, commercial_name: item.product_name,
        generic_name: null, category: "medicine", strength: null, dosage_form: null,
        presentation: null, manufacturer_name: null, currency_code: item.currency_code,
        unit_price: item.unit_price, availability: item.availability,
      };
      const found = current.find((entry) => entry.product.id === item.product_id);
      return found
        ? current.map((entry) => entry.product.id === item.product_id
          ? { product, quantity: Math.min(entry.quantity + item.quantity, item.availability) }
          : entry)
        : [...current, { product, quantity: Math.min(item.quantity, item.availability) }];
    }),
    clear: () => setItems([]),
  };
  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}
type CartContextValue = { items: CartItem[]; add: (product: PortalCatalogItem) => void; addReorder: (item: PortalReorderItem) => void; update: (id: string, quantity: number) => void; clear: () => void };
const CartContext = createContext<CartContextValue | null>(null);
export function usePortalCart() { const value = useContext(CartContext); if (!value) throw new Error("usePortalCart must be used inside PortalCartProvider"); return value; }

const primaryNavigation = [
  ["Home", "/portal", PackageSearch], ["Orders", "/portal/orders", ClipboardList], ["Stock", "/portal/manage/inventory", PackageSearch], ["POS", "/portal/pos", ScanLine], ["Reorder", "/portal/manage/reorder", ShoppingCart], ["Marketplace", "/portal/marketplace", Store], ["Reports", "/portal/pos/reports", FileText],
] as const;
const secondaryNavigation = [
  ["Catalog", "/portal/catalog", PackageSearch], ["Deliveries", "/portal/deliveries", ShoppingCart], ["Invoices", "/portal/invoices", FileText], ["Pharmacy management", "/portal/manage", Settings2], ["Medicine recalls", "/portal/recalls", Bell], ["Notifications", "/portal/notifications", Bell], ["Account", "/portal/account", UserRound], ["Security", "/portal/account/password", KeyRound],
] as const;
export function PortalLayout() {
  const { user, logout } = usePortalAuth(); const { t } = useI18n(); const [open, setOpen] = useState(false); const location = useLocation();
  useEffect(() => setOpen(false), [location.pathname]);
  return <div className="portalWorkspace"><header className="portalTopbar"><button className="portalMenuButton" aria-label={t("Open navigation")} onClick={() => setOpen(true)}><Menu size={21} /></button><Link className="portalBrand" to="/portal"><img className="brandWordmark" src="/medixos-logo-light.png" alt="MedixOS" /><span><small>{t("Pharmacy portal")}</small></span></Link><div className="portalHeaderRight"><LanguageSwitcher /><Link className="portalCartLink" to="/portal/cart" aria-label={t("Open cart")}><ShoppingCart size={19} /><span>{usePortalCart().items.reduce((total, item) => total + item.quantity, 0)}</span></Link><span className="portalUserChip">{user?.pharmacy_name}</span><button className="portalSignout" onClick={() => void logout()} aria-label={t("Sign out")}><LogOut size={18} /></button></div></header><div className={`portalBody ${open ? "portalNavOpen" : ""}`}>{open ? <button className="portalScrim" aria-label={t("Close navigation")} onClick={() => setOpen(false)} /> : null}<aside className="portalNav"><div className="portalNavHeader"><span>{t("Workspace")}</span><button className="portalNavClose" aria-label={t("Close navigation")} onClick={() => setOpen(false)}><X size={18} /></button></div><div className="portalPharmacy"><span className="portalPharmacyIcon">{user?.pharmacy_name.slice(0, 1) || "P"}</span><div><strong>{user?.pharmacy_name}</strong><small>{user?.customer_code}</small></div></div><nav><span className="portalNavSection">{t("Operations")}</span>{primaryNavigation.map(([label, to, Icon]) => <NavLink key={to} to={to} end={to === "/portal"} className={({ isActive }) => `portalNavItem ${isActive ? "active" : ""}`}><Icon size={18} /><span>{t(label)}</span></NavLink>)}<span className="portalNavSection">{t("Workspace")}</span>{secondaryNavigation.map(([label, to, Icon]) => <NavLink key={to} to={to} className={({ isActive }) => `portalNavItem ${isActive ? "active" : ""}`}><Icon size={18} /><span>{t(label)}</span></NavLink>)}</nav><div className="portalNavFooter">{t("Secure customer workspace")}<br /><small>{t("Access is limited to your pharmacy")}</small></div></aside><main className="portalMain"><Outlet /></main></div></div>;
}
