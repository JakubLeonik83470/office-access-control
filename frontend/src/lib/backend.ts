import "server-only";
import { NextResponse } from "next/server";

const IS_PRODUCTION = process.env.NODE_ENV === "production";
const API_URL = (
  process.env.API_URL || (IS_PRODUCTION ? "" : "http://127.0.0.1:9000")
).replace(/\/$/, "");
const API_KEY = process.env.API_KEY || (IS_PRODUCTION ? "" : "dev-only-change-me");
const BACKEND_TIMEOUT_MS = 40_000;
export const ADMIN_SESSION_COOKIE = "admin_session";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export class BackendRequestError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "BackendRequestError";
  }
}

export async function backendRequest(
  path: string,
  method: "GET" | "POST" | "PUT" | "DELETE" = "GET",
  body?: unknown,
  adminSession?: string,
  requestSignal?: AbortSignal,
) {
  if (IS_PRODUCTION && (!API_URL || !API_KEY)) {
    throw new BackendRequestError(
      "W produkcji wymagane są zmienne API_URL i API_KEY.",
      503,
    );
  }
  const response = await fetch(`${API_URL}${path}`, {
    method,
    headers: {
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      Authorization: `Bearer ${API_KEY}`,
      ...(adminSession ? { "X-Admin-Session": adminSession } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store",
    signal: requestSignal
      ? AbortSignal.any([requestSignal, AbortSignal.timeout(BACKEND_TIMEOUT_MS)])
      : AbortSignal.timeout(BACKEND_TIMEOUT_MS),
  });

  let payload: unknown;
  try {
    payload = await response.json();
  } catch (error) {
    if (
      error instanceof DOMException
      && (error.name === "TimeoutError" || error.name === "AbortError")
    ) {
      throw error;
    }
    if (response.ok) {
      throw new BackendRequestError(
        "Backend zwrócił nieprawidłową odpowiedź.",
        502,
      );
    }
    payload = {
      error: `Backend zwrócił nieprawidłową odpowiedź (HTTP ${response.status}).`,
    };
  }
  if (!isRecord(payload)) {
    throw new BackendRequestError("Backend zwrócił nieprawidłową odpowiedź.", 502);
  }

  if (!response.ok) {
    throw new BackendRequestError(
      typeof payload.error === "string"
        ? payload.error
        : `Żądanie zakończyło się kodem ${response.status}.`,
      response.status,
    );
  }

  return payload;
}

export function backendErrorStatus(error: unknown) {
  if (error instanceof BackendRequestError) return error.status;
  if (error instanceof DOMException && error.name === "TimeoutError") return 504;
  return 502;
}

export function backendErrorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Nieoczekiwany błąd aplikacji.";
}

export function backendErrorResponse(error: unknown) {
  return NextResponse.json(
    { error: backendErrorMessage(error) },
    { status: backendErrorStatus(error) },
  );
}
