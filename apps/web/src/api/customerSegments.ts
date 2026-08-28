import { apiRequest } from "./client";
import type { FeatureEntitlementPage } from "../types/api";

export const getPharmacyFeatures = (pharmacyId: string) => apiRequest<FeatureEntitlementPage>(`/api/v1/pharmacies/${pharmacyId}/features`);
export const overridePharmacyFeature = (pharmacyId: string, featureCode: string, state: "locked" | "unlocked", reason: string | null) => apiRequest<FeatureEntitlementPage>(`/api/v1/pharmacies/${pharmacyId}/features/${encodeURIComponent(featureCode)}/override`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ state, reason }) });
