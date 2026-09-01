import { lazy, Suspense, useEffect } from "react";
import { Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";

import { useAuth } from "../../auth/AuthContext";
import { usePortalAuth } from "../../auth/PortalAuthContext";
import { useProfessionalAuth } from "../../auth/ProfessionalAuthContext";
import { useInstitutionalAuth } from "../../auth/InstitutionalAuthContext";
import { useMarketAuth } from "../../auth/MarketAuthContext";
import { PageLoader, InlineError } from "../../components/ui/Feedback";
import { AppLayout } from "../layout/AppLayout";
import { NavigationBlocker, UnsavedChangesProvider } from "../navigation/UnsavedChangesProvider";
import { PortalCartProvider, PortalLayout } from "../../features/portal/PortalLayout";
import { ProfessionalLayout } from "../../features/professional/ProfessionalLayout";
import { ProfessionalWorkspacesPage } from "../../features/admin/professional/ProfessionalWorkspacesPage";
import { InstitutionalCommercialPage } from "../../features/admin/institutional/InstitutionalCommercialPage";
import { InstitutionalLayout } from "../../features/institutional/InstitutionalLayout";
import { useI18n } from "../../lib/i18n";

const LandingPage = lazy(() => import("../../features/public/PublicPages").then(({ LandingPage }) => ({ default: LandingPage })));
const ContactPage = lazy(() => import("../../features/public/PublicPages").then(({ ContactPage }) => ({ default: ContactPage })));
const LoginGatewayPage = lazy(() => import("../../features/public/PublicPages").then(({ LoginGatewayPage }) => ({ default: LoginGatewayPage })));
const AuditPage = lazy(() => import("../../features/admin/audit/AuditPage").then(({ AuditPage }) => ({ default: AuditPage })));
const OrganizationPage = lazy(() => import("../../features/admin/tenant/OrganizationPage").then(({ OrganizationPage }) => ({ default: OrganizationPage })));
const UsersPage = lazy(() => import("../../features/admin/users/UsersPage").then(({ UsersPage }) => ({ default: UsersPage })));
const RolesPage = lazy(() => import("../../features/admin/roles/RolesPage").then(({ RolesPage }) => ({ default: RolesPage })));
const LoginPage = lazy(() => import("../../features/auth/LoginPage").then(({ LoginPage }) => ({ default: LoginPage })));
const PharmaciesPage = lazy(() => import("../../features/pharmacies/PharmaciesPage").then(({ PharmaciesPage }) => ({ default: PharmaciesPage })));
const PharmacyDetailPage = lazy(() => import("../../features/pharmacies/PharmacyDetailPage").then(({ PharmacyDetailPage }) => ({ default: PharmacyDetailPage })));
const ProductDetailPage = lazy(() => import("../../features/catalog/ProductDetailPage").then(({ ProductDetailPage }) => ({ default: ProductDetailPage })));
const ProductsPage = lazy(() => import("../../features/catalog/ProductsPage").then(({ ProductsPage }) => ({ default: ProductsPage })));
const SupplierDetailPage = lazy(() => import("../../features/catalog/SupplierDetailPage").then(({ SupplierDetailPage }) => ({ default: SupplierDetailPage })));
const SuppliersPage = lazy(() => import("../../features/catalog/SuppliersPage").then(({ SuppliersPage }) => ({ default: SuppliersPage })));
const InventoryPage = lazy(() => import("../../features/inventory/InventoryPage").then(({ InventoryPage }) => ({ default: InventoryPage })));
const StockPage = lazy(() => import("../../features/inventory/StockPage").then(({ StockPage }) => ({ default: StockPage })));
const BatchesPage = lazy(() => import("../../features/inventory/BatchesPage").then(({ BatchesPage }) => ({ default: BatchesPage })));
const BatchDetailPage = lazy(() => import("../../features/inventory/BatchDetailPage").then(({ BatchDetailPage }) => ({ default: BatchDetailPage })));
const WarehousePage = lazy(() => import("../../features/inventory/WarehousePage").then(({ WarehousePage }) => ({ default: WarehousePage })));
const WarehouseDetailPage = lazy(() => import("../../features/inventory/WarehouseDetailPage").then(({ WarehouseDetailPage }) => ({ default: WarehouseDetailPage })));
const OrdersPage = lazy(() => import("../../features/orders/OrdersPage").then(({ OrdersPage }) => ({ default: OrdersPage })));
const OrderCreatePage = lazy(() => import("../../features/orders/OrderCreatePage").then(({ OrderCreatePage }) => ({ default: OrderCreatePage })));
const OrderDetailPage = lazy(() => import("../../features/orders/OrderDetailPage").then(({ OrderDetailPage }) => ({ default: OrderDetailPage })));
const PricingPage = lazy(() => import("../../features/orders/PricingPage").then(({ PricingPage }) => ({ default: PricingPage })));
const FulfillmentPage = lazy(() => import("../../features/fulfillment/FulfillmentPage").then(({ FulfillmentPage }) => ({ default: FulfillmentPage })));
const FulfillmentDetailPage = lazy(() => import("../../features/fulfillment/FulfillmentPage").then(({ FulfillmentDetailPage }) => ({ default: FulfillmentDetailPage })));
const DeliveriesPage = lazy(() => import("../../features/logistics/LogisticsPages").then(({ DeliveriesPage }) => ({ default: DeliveriesPage })));
const DeliveryDetailPage = lazy(() => import("../../features/logistics/LogisticsPages").then(({ DeliveryDetailPage }) => ({ default: DeliveryDetailPage })));
const VehiclesPage = lazy(() => import("../../features/logistics/LogisticsPages").then(({ VehiclesPage }) => ({ default: VehiclesPage })));
const InvoicesPage = lazy(() => import("../../features/finance/InvoicesPage").then(({ InvoicesPage }) => ({ default: InvoicesPage })));
const InvoiceDetailPage = lazy(() => import("../../features/finance/InvoicesPage").then(({ InvoiceDetailPage }) => ({ default: InvoiceDetailPage })));
const PaymentsPage = lazy(() => import("../../features/finance/PaymentsPage").then(({ PaymentsPage }) => ({ default: PaymentsPage })));
const ReceivablesPage = lazy(() => import("../../features/finance/ReceivablesPage").then(({ ReceivablesPage }) => ({ default: ReceivablesPage })));
const PurchaseOrdersPage = lazy(() => import("../../features/purchasing/PurchaseOrdersPage").then(({ PurchaseOrdersPage }) => ({ default: PurchaseOrdersPage })));
const PurchaseOrderDetailPage = lazy(() => import("../../features/purchasing/PurchaseOrdersPage").then(({ PurchaseOrderDetailPage }) => ({ default: PurchaseOrderDetailPage })));
const ReceivingPage = lazy(() => import("../../features/purchasing/ReceivingPage").then(({ ReceivingPage }) => ({ default: ReceivingPage })));
const QualityPage = lazy(() => import("../../features/quality/QualityPage").then(({ QualityPage }) => ({ default: QualityPage })));
const RecallPages = () => import("../../features/quality/RecallPages");
const RecallListPage = lazy(() => RecallPages().then(({ RecallListPage }) => ({ default: RecallListPage })));
const RecallDetailPage = lazy(() => RecallPages().then(({ RecallDetailPage }) => ({ default: RecallDetailPage })));
const SupplierQualityPages = () => import("../../features/quality/SupplierQualityPages");
const SupplierReturnListPage = lazy(() => SupplierQualityPages().then(({ SupplierReturnListPage }) => ({ default: SupplierReturnListPage })));
const SupplierReturnDetailPage = lazy(() => SupplierQualityPages().then(({ SupplierReturnDetailPage }) => ({ default: SupplierReturnDetailPage })));
const SupplierClaimsPage = lazy(() => SupplierQualityPages().then(({ SupplierClaimsPage }) => ({ default: SupplierClaimsPage })));
const CustomerRecallPage = lazy(() => RecallPages().then(({ CustomerRecallPage }) => ({ default: CustomerRecallPage })));
const IntelligencePage = lazy(() => import("../../features/intelligence/IntelligencePage").then(({ IntelligencePage }) => ({ default: IntelligencePage })));
const NotificationsPage = lazy(() => import("../../features/notifications/NotificationsPage").then(({ NotificationsPage }) => ({ default: NotificationsPage })));
const PortalPages = () => import("../../features/portal/PortalPages");
const PortalActivationPage = lazy(() => PortalPages().then(({ PortalActivationPage }) => ({ default: PortalActivationPage })));
const PortalAccountPage = lazy(() => PortalPages().then(({ PortalAccountPage }) => ({ default: PortalAccountPage })));
const PortalCartPage = lazy(() => PortalPages().then(({ PortalCartPage }) => ({ default: PortalCartPage })));
const PortalCatalogPage = lazy(() => PortalPages().then(({ PortalCatalogPage }) => ({ default: PortalCatalogPage })));
const PortalDeliveriesPage = lazy(() => PortalPages().then(({ PortalDeliveriesPage }) => ({ default: PortalDeliveriesPage })));
const PortalDeliveryDetailPage = lazy(() => PortalPages().then(({ PortalDeliveryDetailPage }) => ({ default: PortalDeliveryDetailPage })));
const PortalHomePage = lazy(() => PortalPages().then(({ PortalHomePage }) => ({ default: PortalHomePage })));
const PortalInvoiceDetailPage = lazy(() => PortalPages().then(({ PortalInvoiceDetailPage }) => ({ default: PortalInvoiceDetailPage })));
const PortalInvoicesPage = lazy(() => PortalPages().then(({ PortalInvoicesPage }) => ({ default: PortalInvoicesPage })));
const PortalLoginPage = lazy(() => PortalPages().then(({ PortalLoginPage }) => ({ default: PortalLoginPage })));
const PortalNotificationsPage = lazy(() => PortalPages().then(({ PortalNotificationsPage }) => ({ default: PortalNotificationsPage })));
const PortalOrderLifecyclePage = lazy(() => PortalPages().then(({ PortalOrderLifecyclePage }) => ({ default: PortalOrderLifecyclePage })));
const PortalOrdersPage = lazy(() => PortalPages().then(({ PortalOrdersPage }) => ({ default: PortalOrdersPage })));
const PortalPasswordPage = lazy(() => PortalPages().then(({ PortalPasswordPage }) => ({ default: PortalPasswordPage })));
const PortalResetPasswordPage = lazy(() => PortalPages().then(({ PortalResetPasswordPage }) => ({ default: PortalResetPasswordPage })));
const PharmacyManagementPages = () => import("../../features/portal/PharmacyManagementPages");
const PharmacyExpiryPage = lazy(() => PharmacyManagementPages().then(({ PharmacyExpiryPage }) => ({ default: PharmacyExpiryPage })));
const PharmacyInventoryPage = lazy(() => PharmacyManagementPages().then(({ PharmacyInventoryPage }) => ({ default: PharmacyInventoryPage })));
const PharmacyManagementHomePage = lazy(() => PharmacyManagementPages().then(({ PharmacyManagementHomePage }) => ({ default: PharmacyManagementHomePage })));
const PharmacyMovementsPage = lazy(() => PharmacyManagementPages().then(({ PharmacyMovementsPage }) => ({ default: PharmacyMovementsPage })));
const PharmacyProductPage = lazy(() => PharmacyManagementPages().then(({ PharmacyProductPage }) => ({ default: PharmacyProductPage })));
const PharmacyReorderPage = lazy(() => PharmacyManagementPages().then(({ PharmacyReorderPage }) => ({ default: PharmacyReorderPage })));
const ProfessionalPages = () => import("../../features/professional/ProfessionalPages");
const ProfessionalAccountPage = lazy(() => ProfessionalPages().then(({ ProfessionalAccountPage }) => ({ default: ProfessionalAccountPage })));
const ProfessionalActivationPage = lazy(() => ProfessionalPages().then(({ ProfessionalActivationPage }) => ({ default: ProfessionalActivationPage })));
const ProfessionalDashboardPage = lazy(() => ProfessionalPages().then(({ ProfessionalDashboardPage }) => ({ default: ProfessionalDashboardPage })));
const ProfessionalEquipmentPage = lazy(() => ProfessionalPages().then(({ ProfessionalEquipmentPage }) => ({ default: ProfessionalEquipmentPage })));
const ProfessionalLoginPage = lazy(() => ProfessionalPages().then(({ ProfessionalLoginPage }) => ({ default: ProfessionalLoginPage })));
const ProfessionalMedicinesPage = lazy(() => ProfessionalPages().then(({ ProfessionalMedicinesPage }) => ({ default: ProfessionalMedicinesPage })));
const ProfessionalPatientPage = lazy(() => ProfessionalPages().then(({ ProfessionalPatientPage }) => ({ default: ProfessionalPatientPage })));
const ProfessionalPatientsPage = lazy(() => ProfessionalPages().then(({ ProfessionalPatientsPage }) => ({ default: ProfessionalPatientsPage })));
const ProfessionalPrescriptionsPage = lazy(() => ProfessionalPages().then(({ ProfessionalPrescriptionsPage }) => ({ default: ProfessionalPrescriptionsPage })));
const ProfessionalSelectWorkspacePage = lazy(() => ProfessionalPages().then(({ ProfessionalSelectWorkspacePage }) => ({ default: ProfessionalSelectWorkspacePage })));
const ProfessionalSupportPage = lazy(() => ProfessionalPages().then(({ ProfessionalSupportPage }) => ({ default: ProfessionalSupportPage })));
const InstitutionalPages = () => import("../../features/institutional/InstitutionalPages");
const InstitutionalAnalyticsPage = lazy(() => InstitutionalPages().then(({ InstitutionalAnalyticsPage }) => ({ default: InstitutionalAnalyticsPage })));
const InstitutionalCatalogPage = lazy(() => InstitutionalPages().then(({ InstitutionalCatalogPage }) => ({ default: InstitutionalCatalogPage })));
const InstitutionalDashboardPage = lazy(() => InstitutionalPages().then(({ InstitutionalDashboardPage }) => ({ default: InstitutionalDashboardPage })));
const InstitutionalDepartmentsPage = lazy(() => InstitutionalPages().then(({ InstitutionalDepartmentsPage }) => ({ default: InstitutionalDepartmentsPage })));
const InstitutionalFinancePage = lazy(() => InstitutionalPages().then(({ InstitutionalFinancePage }) => ({ default: InstitutionalFinancePage })));
const InstitutionalInventoryPage = lazy(() => InstitutionalPages().then(({ InstitutionalInventoryPage }) => ({ default: InstitutionalInventoryPage })));
const InstitutionalLoginPage = lazy(() => InstitutionalPages().then(({ InstitutionalLoginPage }) => ({ default: InstitutionalLoginPage })));
const InstitutionalOrderDetailPage = lazy(() => InstitutionalPages().then(({ InstitutionalOrderDetailPage }) => ({ default: InstitutionalOrderDetailPage })));
const InstitutionalOrdersPage = lazy(() => InstitutionalPages().then(({ InstitutionalOrdersPage }) => ({ default: InstitutionalOrdersPage })));
const InstitutionalPatientsPage = lazy(() => InstitutionalPages().then(({ InstitutionalPatientsPage }) => ({ default: InstitutionalPatientsPage })));
const InstitutionalProcurementPage = lazy(() => InstitutionalPages().then(({ InstitutionalProcurementPage }) => ({ default: InstitutionalProcurementPage })));
const InstitutionalReturnsPage = lazy(() => InstitutionalPages().then(({ InstitutionalReturnsPage }) => ({ default: InstitutionalReturnsPage })));
const MarketPages = () => import("../../features/market/MarketPages");
const MarketAccountPage = lazy(() => MarketPages().then(({ MarketAccountPage }) => ({ default: MarketAccountPage })));
const MarketHomePage = lazy(() => MarketPages().then(({ MarketHomePage }) => ({ default: MarketHomePage })));
const MarketLayout = lazy(() => MarketPages().then(({ MarketLayout }) => ({ default: MarketLayout })));
const MarketLoginPage = lazy(() => MarketPages().then(({ MarketLoginPage }) => ({ default: MarketLoginPage })));
const MarketMedicinePage = lazy(() => MarketPages().then(({ MarketMedicinePage }) => ({ default: MarketMedicinePage })));
const MarketNotificationsPage = lazy(() => MarketPages().then(({ MarketNotificationsPage }) => ({ default: MarketNotificationsPage })));
const MarketRegisterPage = lazy(() => MarketPages().then(({ MarketRegisterPage }) => ({ default: MarketRegisterPage })));
const MarketRequestCreatePage = lazy(() => MarketPages().then(({ MarketRequestCreatePage }) => ({ default: MarketRequestCreatePage })));
const MarketRequestDetailPage = lazy(() => MarketPages().then(({ MarketRequestDetailPage }) => ({ default: MarketRequestDetailPage })));
const MarketRequestsPage = lazy(() => MarketPages().then(({ MarketRequestsPage }) => ({ default: MarketRequestsPage })));
const MarketReservationDetailPage = lazy(() => MarketPages().then(({ MarketReservationDetailPage }) => ({ default: MarketReservationDetailPage })));
const MarketReservationsPage = lazy(() => MarketPages().then(({ MarketReservationsPage }) => ({ default: MarketReservationsPage })));
const MarketSearchPage = lazy(() => MarketPages().then(({ MarketSearchPage }) => ({ default: MarketSearchPage })));
const MarketVerifyPage = lazy(() => MarketPages().then(({ MarketVerifyPage }) => ({ default: MarketVerifyPage })));
const PortalMarketplacePage = lazy(() => import("../../features/portal/PortalMarketplacePage").then(({ PortalMarketplacePage }) => ({ default: PortalMarketplacePage })));
const PharmacyPOSPages = () => import("../../features/portal/PharmacyPOSPages");
const PharmacyPOSPage = lazy(() => PharmacyPOSPages().then(({ PharmacyPOSPage }) => ({ default: PharmacyPOSPage })));
const PharmacyPOSSaleDetailPage = lazy(() => PharmacyPOSPages().then(({ PharmacyPOSSaleDetailPage }) => ({ default: PharmacyPOSSaleDetailPage })));
const PharmacyPOSClosingPage = lazy(() => PharmacyPOSPages().then(({ PharmacyPOSClosingPage }) => ({ default: PharmacyPOSClosingPage })));
const PharmacyPOSReportsPage = lazy(() => PharmacyPOSPages().then(({ PharmacyPOSReportsPage }) => ({ default: PharmacyPOSReportsPage })));
const PharmacyPOSSettingsPage = lazy(() => PharmacyPOSPages().then(({ PharmacyPOSSettingsPage }) => ({ default: PharmacyPOSSettingsPage })));
const PharmacyPOSSalesPage = lazy(() => PharmacyPOSPages().then(({ PharmacyPOSSalesPage }) => ({ default: PharmacyPOSSalesPage })));
const PharmacyRetailIntelligencePages = () => import("../../features/portal/PharmacyRetailIntelligencePages");
const PharmacyCountDetailPage = lazy(() => PharmacyRetailIntelligencePages().then(({ PharmacyCountDetailPage }) => ({ default: PharmacyCountDetailPage })));
const PharmacyCountsPage = lazy(() => PharmacyRetailIntelligencePages().then(({ PharmacyCountsPage }) => ({ default: PharmacyCountsPage })));
const PharmacyIntelligencePage = lazy(() => PharmacyRetailIntelligencePages().then(({ PharmacyIntelligencePage }) => ({ default: PharmacyIntelligencePage })));
const PharmacyReturnsPage = lazy(() => PharmacyRetailIntelligencePages().then(({ PharmacyReturnsPage }) => ({ default: PharmacyReturnsPage })));
const MarketplaceAdminPage = lazy(() => import("../../features/admin/marketplace/MarketplaceAdminPage").then(({ MarketplaceAdminPage }) => ({ default: MarketplaceAdminPage })));
const SystemStatusPage = lazy(() => import("../../features/admin/system/SystemStatusPage").then(({ SystemStatusPage }) => ({ default: SystemStatusPage })));

function ProtectedRoute() {
  const { status, error, refresh } = useAuth();
  if (status === "loading") return <PageLoader />;
  if (status === "error") return <main className="pageLoader"><InlineError message={error?.message || "The session could not be restored."} onRetry={() => void refresh()} /></main>;
  if (status === "unauthenticated") return <Navigate to="/app/login" replace />;
  return <AppLayout />;
}

function StaffLoginRoute() {
  const { status } = useAuth();
  if (status === "loading") return <PageLoader />;
  if (status === "authenticated") return <Navigate to="/app/admin" replace />;
  return <LoginPage />;
}

function PortalProtectedRoute() {
  const { status, error, refresh } = usePortalAuth();
  if (status === "loading") return <PageLoader />;
  if (status === "error") return <main className="pageLoader"><InlineError message={error?.message || "The portal session could not be restored."} onRetry={() => void refresh()} /></main>;
  if (status === "unauthenticated") return <Navigate to="/portal/login" replace />;
  return <PortalCartProvider><PortalLayout /></PortalCartProvider>;
}

function PortalPublicRoute() {
  const { status } = usePortalAuth();
  if (status === "loading") return <PageLoader />;
  if (status === "authenticated") return <Navigate to="/portal" replace />;
  return <PortalLoginPage />;
}

function ProfessionalProtectedRoute() {
  const { status, error, refresh } = useProfessionalAuth();
  if (status === "loading") return <PageLoader />;
  if (status === "error") return <main className="pageLoader"><InlineError message={error?.message || "The professional workspace could not be loaded."} onRetry={() => void refresh()} /></main>;
  if (status === "unauthenticated") return <Navigate to="/professional/login" replace />;
  return <ProfessionalLayout />;
}

function ProfessionalPublicRoute() {
  const { status } = useProfessionalAuth();
  if (status === "loading") return <PageLoader />;
  if (status === "authenticated") return <Navigate to="/professional/dashboard" replace />;
  return <ProfessionalLoginPage />;
}

function InstitutionalProtectedRoute() { const { status, error, refresh } = useInstitutionalAuth(); if (status === "loading") return <PageLoader />; if (status === "error") return <main className="pageLoader"><InlineError message={error?.message || "The institutional workspace could not be loaded."} onRetry={() => void refresh()} /></main>; if (status === "unauthenticated") return <Navigate to="/institution/login" replace />; return <InstitutionalLayout />; }
function InstitutionalPublicRoute() { const { status } = useInstitutionalAuth(); if (status === "loading") return <PageLoader />; if (status === "authenticated") return <Navigate to="/institution/dashboard" replace />; return <InstitutionalLoginPage />; }
function MarketProtectedRoute() { const { status, error, refresh } = useMarketAuth(); if (status === "loading") return <PageLoader />; if (status === "error") return <main className="marketMain"><InlineError message={error?.message || "The marketplace session could not be restored."} onRetry={() => void refresh()} /></main>; if (status === "unauthenticated") return <Navigate to="/market/login" replace />; return <Outlet />; }
function MarketPublicRoute({ register = false }: { register?: boolean }) { const { status } = useMarketAuth(); if (status === "loading") return <PageLoader />; if (status === "authenticated") return <Navigate to="/market/search" replace />; return register ? <MarketRegisterPage /> : <MarketLoginPage />; }

function RouteTitle() {
  const { pathname } = useLocation();
  const { language } = useI18n();
  useEffect(() => {
    const french = language === "fr";
    const titles: Record<string, [string, string]> = {
      "/": ["Healthcare operations, made clear", "La gestion de santé, en toute clarté"],
      "/login": ["Choose a workspace", "Choisir un espace"],
      "/app/login": ["Staff sign in", "Connexion équipe"],
      "/portal/login": ["Pharmacy portal", "Portail pharmacie"],
      "/professional/login": ["Professional workspace", "Espace professionnel"],
      "/institution/login": ["Institutional workspace", "Espace institutionnel"],
      "/market/login": ["Marketplace", "Réseau pharmacie"],
      "/market/register": ["Create account", "Créer un compte"],
    };
    const title = titles[pathname];
    document.title = `MedixOS — ${title ? title[french ? 1 : 0] : "Healthcare operations"}`;
  }, [language, pathname]);
  return null;
}

export function AppRouter({ enableNavigationGuard = false }: { enableNavigationGuard?: boolean }) {
  return <UnsavedChangesProvider>{enableNavigationGuard ? <NavigationBlocker /> : null}<RouteTitle /><Suspense fallback={<PageLoader />}><Routes>
    <Route path="/" element={<LandingPage />} />
    <Route path="/contact" element={<ContactPage />} />
    <Route path="/login" element={<LoginGatewayPage />} />
    <Route path="/app/login" element={<StaffLoginRoute />} />
    <Route path="/portal/login" element={<PortalPublicRoute />} />
    <Route path="/portal/activate" element={<PortalActivationPage />} />
    <Route path="/portal/reset-password" element={<PortalResetPasswordPage />} />
    <Route path="/professional/login" element={<ProfessionalPublicRoute />} />
    <Route path="/institution/login" element={<InstitutionalPublicRoute />} />
    <Route path="/market" element={<MarketLayout />}>
      <Route index element={<MarketHomePage />} />
      <Route path="login" element={<MarketPublicRoute />} />
      <Route path="register" element={<MarketPublicRoute register />} />
      <Route path="verify" element={<MarketVerifyPage />} />
      <Route path="search" element={<MarketSearchPage />} />
      <Route path="medicines/:id" element={<MarketMedicinePage />} />
      <Route element={<MarketProtectedRoute />}>
        <Route path="requests" element={<MarketRequestsPage />} />
        <Route path="requests/new" element={<MarketRequestCreatePage />} />
        <Route path="requests/:id" element={<MarketRequestDetailPage />} />
        <Route path="reservations" element={<MarketReservationsPage />} />
        <Route path="reservations/:id" element={<MarketReservationDetailPage />} />
        <Route path="notifications" element={<MarketNotificationsPage />} />
        <Route path="account" element={<MarketAccountPage />} />
      </Route>
    </Route>
    <Route path="/professional/activate" element={<ProfessionalActivationPage />} />
    <Route path="/professional/select-workspace" element={<ProfessionalProtectedRoute />}>
      <Route index element={<ProfessionalSelectWorkspacePage />} />
    </Route>
    <Route path="/portal" element={<PortalProtectedRoute />}>
      <Route index element={<PortalHomePage />} />
      <Route path="catalog" element={<PortalCatalogPage />} />
      <Route path="cart" element={<PortalCartPage />} />
      <Route path="orders" element={<PortalOrdersPage />} />
      <Route path="orders/:orderId" element={<PortalOrderLifecyclePage />} />
      <Route path="deliveries" element={<PortalDeliveriesPage />} />
      <Route path="deliveries/:deliveryId" element={<PortalDeliveryDetailPage />} />
      <Route path="invoices" element={<PortalInvoicesPage />} />
      <Route path="invoices/:invoiceId" element={<PortalInvoiceDetailPage />} />
      <Route path="notifications" element={<PortalNotificationsPage />} />
      <Route path="recalls" element={<CustomerRecallPage />} />
      <Route path="account" element={<PortalAccountPage />} />
      <Route path="account/password" element={<PortalPasswordPage />} />
      <Route path="manage" element={<PharmacyManagementHomePage />} />
      <Route path="manage/inventory" element={<PharmacyInventoryPage />} />
      <Route path="manage/inventory/:productId" element={<PharmacyProductPage />} />
      <Route path="manage/expiry" element={<PharmacyExpiryPage />} />
      <Route path="manage/reorder" element={<PharmacyReorderPage />} />
      <Route path="manage/movements" element={<PharmacyMovementsPage />} />
      <Route path="manage/intelligence" element={<PharmacyIntelligencePage />} />
      <Route path="manage/counts" element={<PharmacyCountsPage />} />
      <Route path="manage/counts/:countId" element={<PharmacyCountDetailPage />} />
      <Route path="manage/returns" element={<PharmacyReturnsPage />} />
      <Route path="marketplace" element={<PortalMarketplacePage />} />
      <Route path="pos" element={<PharmacyPOSPage />} />
      <Route path="pos/sales" element={<PharmacyPOSSalesPage />} />
      <Route path="pos/sales/:saleId" element={<PharmacyPOSSaleDetailPage />} />
      <Route path="pos/closing" element={<PharmacyPOSClosingPage />} />
      <Route path="pos/reports" element={<PharmacyPOSReportsPage />} />
      <Route path="pos/settings" element={<PharmacyPOSSettingsPage />} />
    </Route>
    <Route path="/professional" element={<ProfessionalProtectedRoute />}>
      <Route index element={<Navigate to="dashboard" replace />} />
      <Route path="dashboard" element={<ProfessionalDashboardPage />} />
      <Route path="patients" element={<ProfessionalPatientsPage />} />
      <Route path="patients/:patientId" element={<ProfessionalPatientPage />} />
      <Route path="patients/:patientId/encounters" element={<ProfessionalPatientPage />} />
      <Route path="patients/:patientId/prescriptions" element={<ProfessionalPatientPage />} />
      <Route path="prescriptions" element={<ProfessionalPrescriptionsPage />} />
      <Route path="medicines" element={<ProfessionalMedicinesPage />} />
      <Route path="equipment" element={<ProfessionalEquipmentPage />} />
      <Route path="support" element={<ProfessionalSupportPage />} />
      <Route path="account" element={<ProfessionalAccountPage />} />
    </Route>
    <Route path="/institution" element={<InstitutionalProtectedRoute />}>
      <Route index element={<Navigate to="dashboard" replace />} />
      <Route path="dashboard" element={<InstitutionalDashboardPage />} />
      <Route path="analytics" element={<InstitutionalAnalyticsPage />} />
      <Route path="departments" element={<InstitutionalDepartmentsPage />} />
      <Route path="patients" element={<InstitutionalPatientsPage />} />
      <Route path="inventory" element={<InstitutionalInventoryPage />} />
      <Route path="catalog" element={<InstitutionalCatalogPage />} />
      <Route path="procurement" element={<InstitutionalProcurementPage />} />
      <Route path="orders" element={<InstitutionalOrdersPage />} />
      <Route path="orders/:orderId" element={<InstitutionalOrderDetailPage />} />
      <Route path="returns" element={<InstitutionalReturnsPage />} />
      <Route path="recalls" element={<CustomerRecallPage institutional />} />
      <Route path="finance" element={<InstitutionalFinancePage />} />
    </Route>
    <Route path="/app" element={<ProtectedRoute />}>
      <Route index element={<Navigate to="admin" replace />} />
      <Route path="admin" element={<IntelligencePage />} />
      <Route path="admin/organization" element={<OrganizationPage />} />
      <Route path="admin/users" element={<UsersPage />} />
      <Route path="admin/roles" element={<RolesPage />} />
      <Route path="admin/audit" element={<AuditPage />} />
      <Route path="admin/professional" element={<ProfessionalWorkspacesPage />} />
      <Route path="admin/institutional-commercial" element={<InstitutionalCommercialPage />} />
      <Route path="admin/marketplace" element={<MarketplaceAdminPage />} />
      <Route path="admin/system" element={<SystemStatusPage />} />
      <Route path="pharmacies" element={<PharmaciesPage />} />
      <Route path="pharmacies/:pharmacyId" element={<PharmacyDetailPage />} />
      <Route path="products" element={<ProductsPage />} />
      <Route path="products/:productId" element={<ProductDetailPage />} />
      <Route path="suppliers" element={<SuppliersPage />} />
      <Route path="suppliers/:supplierId" element={<SupplierDetailPage />} />
      <Route path="inventory" element={<InventoryPage />} />
      <Route path="inventory/stock" element={<StockPage />} />
      <Route path="inventory/batches" element={<BatchesPage />} />
      <Route path="inventory/batches/:batchId" element={<BatchDetailPage />} />
      <Route path="quality" element={<QualityPage />} />
      <Route path="quality/recalls" element={<RecallListPage />} />
      <Route path="quality/recalls/:caseId" element={<RecallDetailPage />} />
      <Route path="quality/supplier-returns" element={<SupplierReturnListPage />} />
      <Route path="quality/supplier-returns/:returnId" element={<SupplierReturnDetailPage />} />
      <Route path="quality/supplier-claims" element={<SupplierClaimsPage />} />
      <Route path="intelligence" element={<IntelligencePage />} />
      <Route path="notifications" element={<NotificationsPage />} />
      <Route path="warehouses" element={<WarehousePage />} />
      <Route path="warehouses/:warehouseId" element={<WarehouseDetailPage />} />
      <Route path="orders" element={<OrdersPage />} />
      <Route path="orders/new" element={<OrderCreatePage />} />
      <Route path="orders/:orderId" element={<OrderDetailPage />} />
      <Route path="pricing" element={<PricingPage />} />
      <Route path="fulfillment" element={<FulfillmentPage />} />
      <Route path="fulfillment/:fulfillmentId" element={<FulfillmentDetailPage />} />
      <Route path="deliveries" element={<DeliveriesPage />} />
      <Route path="deliveries/:deliveryId" element={<DeliveryDetailPage />} />
      <Route path="vehicles" element={<VehiclesPage />} />
      <Route path="invoices" element={<InvoicesPage />} />
      <Route path="invoices/:invoiceId" element={<InvoiceDetailPage />} />
      <Route path="payments" element={<PaymentsPage />} />
      <Route path="receivables" element={<ReceivablesPage />} />
      <Route path="finance/receivables" element={<ReceivablesPage />} />
      <Route path="purchase-orders" element={<PurchaseOrdersPage />} />
      <Route path="purchase-orders/:orderId" element={<PurchaseOrderDetailPage />} />
      <Route path="receiving" element={<ReceivingPage />} />
    </Route>
    <Route path="*" element={<Navigate to="/app/admin" replace />} />
  </Routes></Suspense></UnsavedChangesProvider>;
}
