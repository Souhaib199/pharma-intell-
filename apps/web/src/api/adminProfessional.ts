import { apiRequest } from "./client";

export type MedicalPractice = { id: string; workspace_id: string; display_name: string; legal_name: string | null; address: string | null; phone: string | null; specialty_category: string | null; status: string };
export type ProfessionalInvitation = { id: string; email: string; full_name: string; role: string; specialty: string | null; professional_title: string | null; registration_identifier: string | null; expires_at: string; accepted_at: string | null; revoked_at: string | null; invitation_url: string | null };
export const getProfessionalWorkspaces = () => apiRequest<MedicalPractice[]>("/api/v1/admin/professional/workspaces");
export const createProfessionalWorkspace = (data: Record<string, unknown>) => apiRequest<MedicalPractice>("/api/v1/admin/professional/workspaces", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
export const createProfessionalInvitation = (workspaceId: string, data: Record<string, unknown>) => apiRequest<ProfessionalInvitation>(`/api/v1/admin/professional/workspaces/${workspaceId}/invitations`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
