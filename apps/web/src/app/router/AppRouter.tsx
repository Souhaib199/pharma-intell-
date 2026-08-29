import { lazy, Suspense } from "react";
import { Navigate, Outlet, Route, Routes } from "react-router-dom";

import { useAuth } from "../../auth/AuthContext";
import { usePortalAuth } from "../../auth/PortalAuthContext";
import { useProfessionalAuth } from "../../auth/ProfessionalAuthContext";
import { useInstitutionalAuth } from "../../auth/InstitutionalAuthContext";
import { useMarketAuth } from "../../auth/MarketAuthContext";
import { PageLoader, InlineError } from "../../components/ui/Feedback";
import { AppLayout } from "../layout/AppLayout";
import { NavigationBlocker, UnsavedChangesProvider } from "../navigation/UnsavedChangesProvider";
import { PortalCartProvider, PortalLayout } from "../../features/portal/PortalLayout";
import { PortalAccountPage, PortalActivationPage, PortalCartPage, PortalCatalogPage, PortalDeliveriesPage, PortalDeliveryDetailPage, PortalHomePage, PortalInvoiceDetailPage, PortalInvoicesPage, PortalLoginPage, PortalNotificationsPage, PortalOrderLifecyclePage, PortalOrdersPage, PortalPasswordPage, PortalResetPasswordPage } from "../../features/portal/PortalPages";
import { PharmacyExpiryPage, PharmacyInventoryPage, PharmacyManagementHomePage, PharmacyMovementsPage, PharmacyProductPage, PharmacyReorderPage } from "../../features/portal/PharmacyManagementPages";
import { ProfessionalAccountPage, ProfessionalActivationPage, ProfessionalDashboardPage, ProfessionalEquipmentPage, ProfessionalLoginPage, ProfessionalMedicinesPage, ProfessionalPatientPage, ProfessionalPatientsPage, ProfessionalSelectWorkspacePage, ProfessionalSupportPage } from "../../features/professional/ProfessionalPages";
import { ProfessionalLayout } from "../../features/professional/ProfessionalLayout";
import { ProfessionalWorkspacesPage } from "../../features/admin/professional/ProfessionalWorkspacesPage";
import { InstitutionalCommercialPage } from "../../features/admin/institutional/InstitutionalCommercialPage";
import { InstitutionalLayout } from "../../features/institutional/InstitutionalLayout";
import { InstitutionalAnalyticsPage, InstitutionalCatalogPage, InstitutionalDashboardPage, InstitutionalDepartmentsPage, InstitutionalFinancePage, InstitutionalInventoryPage, InstitutionalLoginPage, InstitutionalOrderDetailPage, InstitutionalOrdersPage, InstitutionalPatientsPage, InstitutionalProcurementPage, InstitutionalReturnsPage } from "../../features/institutional/InstitutionalPages";
import { MarketAccountPage, MarketHomePage, MarketLayout, MarketLoginPage, MarketMedicinePage, MarketNotificationsPage, MarketRegisterPage, MarketRequestCreatePage, MarketRequestDetailPage, MarketRequestsPage, MarketReservationDetailPage, MarketReservationsPage, MarketSearchPage, MarketVerifyPage } from "../../features/market/MarketPages";
import { PortalMarketplacePage } from "../../features/portal/PortalMarketplacePage";
import { PharmacyPOSPage, PharmacyPOSSaleDetailPage, PharmacyPOSClosingPage, PharmacyPOSReportsPage, PharmacyPOSSettingsPage, PharmacyPOSSalesPage } from "../../features/portal/PharmacyPOSPages";
import { PharmacyCountDetailPage, PharmacyCountsPage, PharmacyIntelligencePage, PharmacyReturnsPage } from "../../features/portal/PharmacyRetailIntelligencePages";
import { MarketplaceAdminPage } from "../../features/admin/marketplace/MarketplaceAdminPage";
import { SystemStatusPage } from "../../features/admin/system/SystemStatusPage";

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
const IntelligencePage = lazy(() => import("../../features/intelligence/IntelligencePage").then(({ IntelligencePage }) => ({ default: IntelligencePage })));
const NotificationsPage = lazy(() => import("../../features/notifications/NotificationsPage").then(({ NotificationsPage }) => ({ default: NotificationsPage })));

function ProtectedRoute() {
  const { status, error, refresh } = useAuth();
  if (status === "loading") return <PageLoader />;
  if (status === "error") return <main className="pageLoader"><InlineError message={error?.message || "The session could not be restored."} onRetry={() => void refresh()} /></main>;
  if (status === "unauthenticated") return <Navigate to="/login" replace />;
  return <AppLayout />;
}

function PublicRoute() {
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

export function AppRouter({ enableNavigationGuard = false }: { enableNavigationGuard?: boolean }) {
  return <UnsavedChangesProvider>{enableNavigationGuard ? <NavigationBlocker /> : null}<Suspense fallback={<PageLoader />}><Routes>
    <Route path="/login" element={<PublicRoute />} />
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
      <Route path="purchase-orders" element={<PurchaseOrdersPage />} />
      <Route path="purchase-orders/:orderId" element={<PurchaseOrderDetailPage />} />
      <Route path="receiving" element={<ReceivingPage />} />
    </Route>
    <Route path="*" element={<Navigate to="/app/admin" replace />} />
  </Routes></Suspense></UnsavedChangesProvider>;
}
