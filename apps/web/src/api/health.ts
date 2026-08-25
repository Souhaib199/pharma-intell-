import { apiRequest } from "./client";

export type HealthResponse = {
  status: "ok";
  service: string;
};

export async function getHealth(): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/api/v1/health");
}
