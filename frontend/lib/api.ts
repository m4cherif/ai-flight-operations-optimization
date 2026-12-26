import type { BenchmarkReport, OptimizeRequest, RunResult } from "@/types/api";

/** Unset in the static demonstration build. Inlined at build time by Next.js. */
export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/$/, "");

export class RequestError extends Error {}

/** FastAPI returns a string detail for its own errors and a list for validation errors. */
export function errorMessage(body: unknown, status: number): string {
  const detail =
    typeof body === "object" && body !== null && "detail" in body ? body.detail : undefined;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item: { loc?: unknown[]; msg?: string }) =>
        [item.loc?.slice(1).join("."), item.msg].filter(Boolean).join(": "),
      )
      .join("; ");
  }
  return `Request failed with HTTP status ${status}.`;
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new RequestError(`Could not reach ${url}. Check that the server is running.`);
  }
  const body: unknown = await response.json().catch(() => undefined);
  if (!response.ok) throw new RequestError(errorMessage(body, response.status));
  if (body === undefined) throw new RequestError(`${url} did not return valid JSON.`);
  return body as T;
}

export function fetchDemoReport(signal?: AbortSignal): Promise<BenchmarkReport> {
  return request("/demo/benchmarks.json", { signal });
}

export function fetchDemoResult(scenarioId: string, signal?: AbortSignal): Promise<RunResult> {
  return request(`/demo/${encodeURIComponent(scenarioId)}.json`, { signal });
}

export function checkHealth(signal?: AbortSignal): Promise<{ status: string }> {
  return request(`${API_BASE_URL}/health`, { signal });
}

export function optimize(body: OptimizeRequest): Promise<RunResult> {
  return request(`${API_BASE_URL}/api/v1/optimize`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
