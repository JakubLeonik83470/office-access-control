import type {
  Employee,
  EmployeeInput,
  EmployeeUpdate,
  FaceScanJob,
  PhotoCaptureJob,
} from "./models/employee";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

async function request(
  path: string,
  method = "GET",
  body?: unknown,
  requestSignal?: AbortSignal,
) {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 45_000);
  const abortRequest = () => controller.abort(requestSignal?.reason);
  if (requestSignal?.aborted) {
    abortRequest();
  } else {
    requestSignal?.addEventListener("abort", abortRequest, { once: true });
  }

  try {
    const response = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    });
    let payload: unknown;
    try {
      payload = await response.json();
    } catch (error) {
      if (controller.signal.aborted) throw error;
      throw new Error("Serwer zwrócił nieprawidłową odpowiedź.");
    }
    if (!isRecord(payload)) {
      throw new Error("Serwer zwrócił nieprawidłową odpowiedź.");
    }
    if (!response.ok) {
      const message = typeof payload.error === "string"
        ? payload.error
        : "Operacja nie powiodła się.";
      throw new Error(message);
    }
    return payload;
  } catch (error) {
    if (controller.signal.aborted && !requestSignal?.aborted) {
      throw new Error("Żądanie przekroczyło limit czasu. Spróbuj ponownie.");
    }
    throw error;
  } finally {
    window.clearTimeout(timeout);
    requestSignal?.removeEventListener("abort", abortRequest);
  }
}

export const employeeApi = {
  list: () => request("/api/employees").then((value) => value.employees as Employee[]),
  add: (employee: EmployeeInput) => request("/api/employees", "POST", employee)
    .then((value) => ({
      employee_id: typeof value.employee_id === "string" ? value.employee_id : null,
      pin: typeof value.pin === "string" ? value.pin : null,
    })),
  update: (id: string, employee: EmployeeUpdate) =>
    request(`/api/employees/${encodeURIComponent(id)}`, "PUT", employee),
  regeneratePin: (id: string) =>
    request(`/api/employees/${encodeURIComponent(id)}/pin`, "POST"),
  remove: (id: string) => request(`/api/employees/${encodeURIComponent(id)}`, "DELETE"),
  photoStatus: (id: string) =>
    request(`/api/employees/${encodeURIComponent(id)}/photos`) as Promise<PhotoCaptureJob>,
  sendPhotoFrame: (id: string, image: string, signal?: AbortSignal) =>
    request(`/api/employees/${encodeURIComponent(id)}/photos/frame`, "POST", { image }, signal) as Promise<PhotoCaptureJob>,
  cancelPhotoCapture: (id: string) =>
    request(`/api/employees/${encodeURIComponent(id)}/photos`, "DELETE") as Promise<{
      cancelled: boolean;
    }>,
};

export const authApi = {
  login: (username: string, password: string) =>
    request("/api/auth/login", "POST", { username, password }),
  me: () => request("/api/auth/me"),
  logout: () => request("/api/auth/logout", "POST"),
};

export const recognitionApi = {
  verifyPin: (pin: string) =>
    request("/api/recognition/pin", "POST", { pin }) as Promise<{
      allowed: boolean;
      employee?: Employee;
    }>,
  startScan: () => request("/api/recognition/scan", "POST") as Promise<{
    scan_id: string;
    status: "liveness";
  }>,
  sendScanFrame: (id: string, image: string, signal?: AbortSignal) =>
    request(`/api/recognition/scans/${encodeURIComponent(id)}`, "POST", { image }, signal) as Promise<{
      status: "liveness" | "scanning";
      stage: string;
    }>,
  cancelScan: (id: string) =>
    request(`/api/recognition/scans/${encodeURIComponent(id)}`, "DELETE") as Promise<{
      cancelled: boolean;
      status?: string;
    }>,
  scanStatus: (id: string) =>
    request(`/api/recognition/scans/${encodeURIComponent(id)}`) as Promise<FaceScanJob>,
};
