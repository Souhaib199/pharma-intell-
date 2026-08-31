import { apiRequest } from "./client";
import type { ApiPage, BatchTrace, RecallCase, RecallRecipient } from "../types/api";

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const getRecallCases = (page = 1, pageSize = 25, search = "") => {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (search.trim()) params.set("search", search.trim());
  return apiRequest<ApiPage<RecallCase>>(`/api/v1/quality/recalls?${params}`);
};
export const getRecallCase = (caseId: string) => apiRequest<RecallCase>(`/api/v1/quality/recalls/${caseId}`);
export const createRecallCase = (data: {
  reference: string;
  source_authority: string;
  official_reference: string;
  notice_received_at: string;
  effective_at?: string;
  target_action_deadline?: string;
  reason: string;
  instructions: string;
}) => apiRequest<RecallCase>("/api/v1/quality/recalls", json("POST", data));
export const scopeRecallBatch = (caseId: string, batch_id: string) => apiRequest<RecallCase>(
  `/api/v1/quality/recalls/${caseId}/batches`, json("POST", { batch_id }),
);
export const reviewRecall = (caseId: string) => apiRequest<RecallCase>(`/api/v1/quality/recalls/${caseId}/review`, { method: "POST" });
export const activateRecall = (caseId: string) => apiRequest<RecallCase>(`/api/v1/quality/recalls/${caseId}/activate`, { method: "POST" });
export const closeRecall = (caseId: string, override = false, reason?: string) => apiRequest<RecallCase>(
  `/api/v1/quality/recalls/${caseId}/close`, json("POST", { override, reason }),
);
export const receiveRecallReturn = (caseId: string, data: { recipient_id: string; quantity: number; quarantine_location_id: string }) => apiRequest<RecallCase>(
  `/api/v1/quality/recalls/${caseId}/returns`, json("POST", { ...data, idempotency_key: crypto.randomUUID() }),
);
export const linkRecallFinance = (caseId: string, data: { status: "pending_review"; amount: string; currency_code: string }) => apiRequest<RecallCase>(
  `/api/v1/quality/recalls/${caseId}/finance`, json("POST", { ...data, idempotency_key: crypto.randomUUID() }),
);
export const acknowledgeRecallRecipient = (caseId: string, recipientId: string, remaining_quantity: number, notes?: string) => apiRequest<RecallRecipient>(
  `/api/v1/quality/recalls/${caseId}/recipients/${recipientId}/acknowledge`, json("POST", {
    remaining_quantity, notes, channel: "manual", idempotency_key: crypto.randomUUID(),
  }),
);
export const getBatchTrace = (batchId: string) => apiRequest<BatchTrace>(`/api/v1/quality/recalls/batches/${batchId}/trace`);
export const getPortalRecalls = () => apiRequest<RecallCase[]>("/api/v1/portal/recalls");
export const acknowledgePortalRecall = (recipientId: string, remaining_quantity: number, notes?: string) => apiRequest<RecallRecipient>(
  `/api/v1/portal/recalls/${recipientId}/acknowledge`, json("POST", {
    remaining_quantity, notes, channel: "portal", idempotency_key: crypto.randomUUID(),
  }),
);
export const getInstitutionRecalls = () => apiRequest<RecallCase[]>("/api/v1/institution/recalls");
export const acknowledgeInstitutionRecall = (recipientId: string, remaining_quantity: number, notes?: string) => apiRequest<RecallRecipient>(
  `/api/v1/institution/recalls/${recipientId}/acknowledge`, json("POST", {
    remaining_quantity, notes, channel: "portal", idempotency_key: crypto.randomUUID(),
  }),
);
