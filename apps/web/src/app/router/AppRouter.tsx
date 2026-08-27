import { Navigate, Route, Routes } from "react-router-dom";

import { useAuth } from "../../auth/AuthContext";
import { PageLoader, InlineError } from "../../components/ui/Feedback";
import { AppLayout } from "../layout/AppLayout";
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

export function AppRouter() {
  return <Routes>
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
    </Route>
    <Route path="*" element={<Navigate to="/app/admin" replace />} />
  </Routes>;
}
