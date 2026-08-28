import { apiRequest } from "./client";

export type InstitutionalWorkspace = { id: string; workspace_type: string; display_name: string; role: string; capabilities: string[] };
export type InstitutionalMe = { portal_user_id: string; email: string; workspace: InstitutionalWorkspace };
export type Department = { id: string; code: string; name: string; department_type: string; active: boolean };
export type InstitutionalPatient = { id: string; patient_reference: string; first_name: string; last_name: string; status: string };

export function institutionalLogin(email: string, password: string) { return apiRequest<InstitutionalMe>("/api/v1/institution/login", { method: "POST", body: JSON.stringify({ email, password }), headers: { "Content-Type": "application/json" } }); }
export function institutionalMe(workspaceId?: string) { return apiRequest<InstitutionalMe>("/api/v1/institution/me", workspaceId ? { headers: { "X-Institution-Workspace-ID": workspaceId } } : undefined); }
export function institutionalWorkspaces() { return apiRequest<InstitutionalWorkspace[]>("/api/v1/institution/workspaces"); }
export function institutionalDashboard(workspaceId: string) { return apiRequest<{ workspace_id: string; departments: number; open_episodes: number; pending_procurement: number }>("/api/v1/institution/dashboard", { headers: { "X-Institution-Workspace-ID": workspaceId } }); }
export function institutionalDepartments(workspaceId: string) { return apiRequest<Department[]>("/api/v1/institution/departments", { headers: { "X-Institution-Workspace-ID": workspaceId } }); }
export function institutionalPatients(workspaceId: string) { return apiRequest<InstitutionalPatient[]>("/api/v1/institution/patients", { headers: { "X-Institution-Workspace-ID": workspaceId } }); }
