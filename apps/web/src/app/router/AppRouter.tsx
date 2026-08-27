import { Navigate, Route, Routes } from "react-router-dom";

import { useAuth } from "../../auth/AuthContext";
import { PageLoader, InlineError } from "../../components/ui/Feedback";
import { AppLayout } from "../layout/AppLayout";
import { NavigationBlocker, UnsavedChangesProvider } from "../navigation/UnsavedChangesProvider";
import { AuditPage } from "../../features/admin/audit/AuditPage";
import { OrganizationPage } from "../../features/admin/tenant/OrganizationPage";
import { UsersPage } from "../../features/admin/users/UsersPage";
import { RolesPage } from "../../features/admin/roles/RolesPage";
import { OverviewPage } from "../../features/admin/OverviewPage";
import { LoginPage } from "../../features/auth/LoginPage";
import { PharmaciesPage } from "../../features/pharmacies/PharmaciesPage";
import { PharmacyDetailPage } from "../../features/pharmacies/PharmacyDetailPage";
import { ProductDetailPage } from "../../features/catalog/ProductDetailPage";
import { ProductsPage } from "../../features/catalog/ProductsPage";
import { SupplierDetailPage } from "../../features/catalog/SupplierDetailPage";
import { SuppliersPage } from "../../features/catalog/SuppliersPage";
import { InventoryPage } from "../../features/inventory/InventoryPage";
import { StockPage } from "../../features/inventory/StockPage";
import { BatchesPage } from "../../features/inventory/BatchesPage";
import { BatchDetailPage } from "../../features/inventory/BatchDetailPage";
import { WarehousePage } from "../../features/inventory/WarehousePage";
import { WarehouseDetailPage } from "../../features/inventory/WarehouseDetailPage";
import { OrdersPage } from "../../features/orders/OrdersPage";
import { OrderCreatePage } from "../../features/orders/OrderCreatePage";
import { OrderDetailPage } from "../../features/orders/OrderDetailPage";
import { PricingPage } from "../../features/orders/PricingPage";
import { FulfillmentDetailPage, FulfillmentPage } from "../../features/fulfillment/FulfillmentPage";
import { DeliveriesPage, DeliveryDetailPage, VehiclesPage } from "../../features/logistics/LogisticsPages";
import { InvoiceDetailPage, InvoicesPage } from "../../features/finance/InvoicesPage";
import { PaymentsPage } from "../../features/finance/PaymentsPage";
import { ReceivablesPage } from "../../features/finance/ReceivablesPage";
import { PurchaseOrderDetailPage, PurchaseOrdersPage } from "../../features/purchasing/PurchaseOrdersPage";
import { ReceivingPage } from "../../features/purchasing/ReceivingPage";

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

export function AppRouter({ enableNavigationGuard = false }: { enableNavigationGuard?: boolean }) {
  return <UnsavedChangesProvider>{enableNavigationGuard ? <NavigationBlocker /> : null}<Routes>
    <Route path="/login" element={<PublicRoute />} />
    <Route path="/app" element={<ProtectedRoute />}>
      <Route index element={<Navigate to="admin" replace />} />
      <Route path="admin" element={<OverviewPage />} />
      <Route path="admin/organization" element={<OrganizationPage />} />
      <Route path="admin/users" element={<UsersPage />} />
      <Route path="admin/roles" element={<RolesPage />} />
      <Route path="admin/audit" element={<AuditPage />} />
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
  </Routes></UnsavedChangesProvider>;
}
