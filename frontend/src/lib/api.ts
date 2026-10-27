/**
 * API client abstraction.
 *
 * All backend communication goes through the Next.js proxy routes under
 * /api/* (e.g. /api/query, /api/documents). Those routes attach the httpOnly
 * access-token cookie as an Authorization header server-side, so the browser
 * only ever talks to the Next.js origin. Requests use `credentials: "include"`
 * so the auth cookies are sent with every call.
 */

import { config } from "@/config";
import type {
  AnswerResponse,
  DocumentListResponse,
  DocumentRead,
  IngestionJobRead,
  QueryEvent,
  QueryRequest,
} from "@/lib/types";

export interface HealthResponse {
  status: string;
  app_name: string;
  environment: string;
  version: string;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      cache: "no-store",
      credentials: "include",
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.body && !(init.body instanceof FormData)
          ? { "Content-Type": "application/json" }
          : {}),
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError(0, "Unable to reach the backend service.");
  }

  if (!response.ok) {
    let message = `Request failed (${response.status}).`;
    try {
      const data = await response.json();
      if (data?.detail) message = data.detail;
    } catch {
      /* non-JSON error body — keep default message */
    }
    throw new ApiError(response.status, message);
  }

  return (await response.json()) as T;
}

/** Parse one SSE frame body ("data: ...\n\n") into an object. */
function parseSseData(line: string): QueryEvent | null {
  const trimmed = line.trim();
  if (!trimmed.startsWith("data:")) return null;
  const payload = trimmed.slice(5).trim();
  if (!payload) return null;
  try {
    return JSON.parse(payload) as QueryEvent;
  } catch {
    return null;
  }
}

export const api = {
  /**
   * Health check against the backend directly (no auth needed).
   */
  getHealth: (): Promise<HealthResponse> =>
    request<HealthResponse>(`${config.apiBaseUrl}/health`),

  // --- Query ---

  /** Run the agent and get a complete AnswerResponse (no streaming). */
  querySync: (payload: QueryRequest): Promise<AnswerResponse> =>
    request<AnswerResponse>("/api/query/sync", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  /**
   * Run the agent and consume the SSE stream from /api/query.
   *
   * `onEvent` is called for every SSE event (understanding, retrieving,
   * ranking, conflicts, generating, verifying, complete). Resolves when the
   * stream ends.
   */
  async streamQuery(
    payload: QueryRequest,
    onEvent: (event: QueryEvent) => void,
    signal?: AbortSignal
  ): Promise<void> {
    const response = await fetch("/api/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      credentials: "include",
      signal,
    });

    if (!response.ok) {
      let message = `Query failed (${response.status}).`;
      try {
        const data = await response.json();
        if (data?.detail) message = data.detail;
      } catch {
        /* ignore */
      }
      throw new ApiError(response.status, message);
    }

    if (!response.body) throw new ApiError(0, "Streaming not supported.");

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    try {
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });

        // Split on the SSE frame boundary.
        const frames = buffer.split("\n\n");
        buffer = frames.pop() ?? "";

        for (const frame of frames) {
          const event = parseSseData(frame);
          if (event) onEvent(event);
        }
      }

      // Flush any remaining frame.
      if (buffer.trim()) {
        const event = parseSseData(buffer);
        if (event) onEvent(event);
      }
    } finally {
      reader.releaseLock();
    }
  },

  // --- Documents ---

  listDocuments: (page = 1, pageSize = 20): Promise<DocumentListResponse> =>
    request<DocumentListResponse>(
      `/api/documents?page=${page}&page_size=${pageSize}`
    ),

  uploadDocument: (formData: FormData): Promise<DocumentRead> =>
    request<DocumentRead>("/api/documents", {
      method: "POST",
      body: formData, // multipart — Content-Type set by browser with boundary
    }),

  deleteDocument: (documentId: string): Promise<{ success: boolean }> =>
    request<{ success: boolean }>(`/api/documents/${documentId}`, {
      method: "DELETE",
    }),

  // --- Ingestion jobs ---

  listIngestJobs: (limit = 10): Promise<IngestionJobRead[]> =>
    request<IngestionJobRead[]>(`/api/ingest?limit=${limit}`),
};