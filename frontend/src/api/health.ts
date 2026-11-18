import { apiGet } from "./client";

export interface Health {
  status: "ok";
  app: string;
  version: string;
  ai_provider: string;
  frontend_built: boolean;
}

export function getHealth(signal?: AbortSignal): Promise<Health> {
  return apiGet<Health>("/health", signal);
}
