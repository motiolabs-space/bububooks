// Thin fetch wrapper. All requests go to the local BubuBook backend under /api.
import { id } from "../i18n/id";

export const API_BASE = "/api";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/**
 * A validation error (422) lists the fields that were refused, in English. Name the
 * first field we know in Bahasa Indonesia; the English text is never shown.
 */
function validationMessage(detail: unknown[]): string {
  const labels: Record<string, string> = id.errors.fields;
  for (const item of detail) {
    if (!item || typeof item !== "object" || !("loc" in item)) continue;
    const loc = (item as { loc: unknown }).loc;
    if (!Array.isArray(loc)) continue;
    for (let index = loc.length - 1; index >= 0; index -= 1) {
      const part: unknown = loc[index];
      if (typeof part === "string" && Object.hasOwn(labels, part)) {
        return id.errors.invalidField(labels[part] ?? part);
      }
    }
  }
  return id.errors.invalid;
}

/** The backend answers errors as `{"detail": "..."}` in Bahasa Indonesia. */
async function errorMessage(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (body && typeof body === "object" && "detail" in body) {
      const detail = (body as { detail: unknown }).detail;
      // The framework's own 404 (an address the backend does not have) is English.
      if (response.status === 404 && detail === "Not Found") return id.errors.notFound;
      if (typeof detail === "string" && detail.trim()) return detail;
      if (Array.isArray(detail) && detail.length > 0) return validationMessage(detail);
    }
  } catch {
    // Not JSON: fall through to the generic message.
  }
  return id.common.requestFailed;
}

async function request<T>(method: string, path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      method,
      headers: { Accept: "application/json", ...init.headers },
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, id.common.serverUnreachable);
  }
  if (!response.ok) {
    throw new ApiError(response.status, await errorMessage(response));
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  return request<T>("GET", path, { signal });
}

function withJson(body: unknown): RequestInit {
  if (body === undefined) return {};
  return { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } };
}

export function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return request<T>("POST", path, withJson(body));
}

export function apiPut<T>(path: string, body?: unknown): Promise<T> {
  return request<T>("PUT", path, withJson(body));
}

export function apiPatch<T>(path: string, body?: unknown): Promise<T> {
  return request<T>("PATCH", path, withJson(body));
}

export function apiDelete<T = void>(path: string): Promise<T> {
  return request<T>("DELETE", path);
}

/** Multipart upload; the browser sets the content type and boundary. */
export function apiUpload<T>(path: string, form: FormData): Promise<T> {
  return request<T>("POST", path, { body: form });
}

/** Builds `?a=1&b=2`, leaving out empty values. */
export function query(params: Record<string, string | number | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : id.common.requestFailed;
}
