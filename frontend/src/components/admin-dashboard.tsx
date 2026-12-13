"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { authApi, employeeApi } from "@/lib/api";
import { captureFrame } from "@/lib/capture-frame";
import type { Employee, EmployeeInput } from "@/lib/models/employee";

const emptyForm: EmployeeInput = {
  first_name: "",
  last_name: "",
};

function errorMessage(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}

export default function AdminDashboard() {
  const router = useRouter();
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [form, setForm] = useState<EmployeeInput>(emptyForm);
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [status, setStatus] = useState("Sprawdzanie sesji administratora...");
  const [visiblePins, setVisiblePins] = useState<Set<string>>(new Set());
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editNames, setEditNames] = useState({
    first_name: "",
    last_name: "",
  });
  const [addingEmployee, setAddingEmployee] = useState(false);
  const [cameraStream, setCameraStream] = useState<MediaStream | null>(null);
  const [enrollmentId, setEnrollmentId] = useState<string | null>(null);
  const pollTimer = useRef<number | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const refresh = useCallback(async () => {
    setEmployees(await employeeApi.list());
  }, []);

  const stopCamera = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setCameraStream(null);
  }, []);

  useEffect(() => {
    let active = true;
    authApi.me()
      .then(async () => {
        await refresh();
        if (active) {
          setStatus("Zarządzaj listą pracowników.");
          setReady(true);
        }
      })
      .catch(() => {
        if (active) router.replace("/login");
      });

    return () => {
      active = false;
      if (pollTimer.current !== null) window.clearTimeout(pollTimer.current);
    };
  }, [refresh, router]);

  useEffect(() => {
    if (!videoRef.current || !cameraStream) return;
    videoRef.current.srcObject = cameraStream;
    void videoRef.current.play().catch((error: unknown) => {
      setStatus(errorMessage(error, "Nie udało się uruchomić kamery."));
    });
  }, [cameraStream]);

  useEffect(() => () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
  }, []);

  async function logout() {
    setBusy(true);
    try {
      await authApi.logout();
      router.replace("/");
    } catch (error) {
      setStatus(errorMessage(error, "Nie udało się wylogować."));
      setBusy(false);
    }
  }

  const pollPhotoCapture = useCallback(async (employeeId: string) => {
    pollTimer.current = null;
    try {
      const job = await employeeApi.photoStatus(employeeId);
      if (
        job.status === "verifying"
        || job.status === "capturing"
        || job.status === "training"
      ) {
        setStatus(job.status === "training"
          ? `Trwa tworzenie profilu twarzy pracownika ${employeeId}...`
          : `Trwa kontrola żywości i zbieranie zdjęć: ${job.photos_saved || 0}/200...`);
        pollTimer.current = window.setTimeout(() => pollPhotoCapture(employeeId), 1200);
        return;
      }

      if (job.status === "completed") {
        await refresh();
        setForm(emptyForm);
        setStatus(`Dodano pracownika ${employeeId} i przygotowano jego profil twarzy.`);
        setAddingEmployee(false);
        setBusy(false);
        return;
      }

      if (job.employee_created) await refresh();
      throw new Error(
        `${job.employee_created ? "Pracownik został dodany, ale " : "Pracownik nie został dodany: "}${job.error || "przygotowanie profilu nie powiodło się"}`,
      );
    } catch (error) {
      setStatus(errorMessage(error, "Nie udało się dokończyć dodawania pracownika."));
      setAddingEmployee(false);
      setBusy(false);
    }
  }, [refresh]);

  useEffect(() => {
    if (!cameraStream || !enrollmentId) return;
    const activeEmployeeId = enrollmentId;
    const controller = new AbortController();
    let active = true;
    let timer: number | null = null;

    async function sendNextFrame() {
      if (!active) return;
      const video = videoRef.current;
      if (
        !video
        || video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA
        || video.videoWidth === 0
      ) {
        timer = window.setTimeout(() => void sendNextFrame(), 80);
        return;
      }

      try {
        const image = await captureFrame(video);
        const response = await employeeApi.sendPhotoFrame(
          activeEmployeeId,
          image,
          controller.signal,
        );
        if (!active) return;
        setStatus(`${response.message || "Trwa zbieranie zdjęć..."} ${response.photos_saved || 0}/200`);
        if (response.status === "training") {
          active = false;
          setEnrollmentId(null);
          stopCamera();
          void pollPhotoCapture(activeEmployeeId);
          return;
        }
      } catch (error) {
        if (!active) return;
        active = false;
        setEnrollmentId(null);
        stopCamera();
        let message = errorMessage(error, "Nie udało się zebrać zdjęć.");
        try {
          await employeeApi.cancelPhotoCapture(activeEmployeeId);
        } catch (cancelError) {
          message += ` Nie udało się anulować rejestracji: ${errorMessage(cancelError, "błąd serwera")}`;
        }
        setStatus(message);
        setAddingEmployee(false);
        setBusy(false);
        return;
      }
      timer = window.setTimeout(() => void sendNextFrame(), 60);
    }

    timer = window.setTimeout(() => void sendNextFrame(), 80);
    return () => {
      active = false;
      controller.abort();
      if (timer !== null) window.clearTimeout(timer);
      if (streamRef.current && activeEmployeeId) {
        void employeeApi.cancelPhotoCapture(activeEmployeeId).catch((error: unknown) => {
          console.error("Nie udało się anulować rejestracji po zamknięciu strony.", error);
        });
      }
    };
  }, [cameraStream, enrollmentId, pollPhotoCapture, stopCamera]);

  async function cancelEnrollment() {
    if (!enrollmentId) return;
    setBusy(true);
    try {
      await employeeApi.cancelPhotoCapture(enrollmentId);
      setStatus("Anulowano zbieranie zdjęć.");
    } catch (error) {
      setStatus(errorMessage(error, "Nie udało się anulować zbierania zdjęć."));
    } finally {
      setEnrollmentId(null);
      stopCamera();
      setAddingEmployee(false);
      setBusy(false);
    }
  }

  async function addEmployee(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const employee = {
      first_name: form.first_name.trim(),
      last_name: form.last_name.trim(),
    };
    if (!window.confirm(
      "Przeglądarka poprosi o dostęp do kamery. Zdjęcia zostaną wykorzystane wyłącznie do utworzenia profilu twarzy, a następnie usunięte. Kontynuować?",
    )) return;

    setBusy(true);
    setAddingEmployee(true);
    setStatus("Otwieram kamerę przeglądarki...");
    let stream: MediaStream | null = null;
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error("Ta przeglądarka nie udostępnia kamery.");
      }
      stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } },
      });
      const created = await employeeApi.add(employee);
      if (!created.employee_id) {
        throw new Error("Serwer nie zwrócił ID nowego pracownika.");
      }
      streamRef.current = stream;
      setCameraStream(stream);
      setEnrollmentId(created.employee_id);
      setStatus("Oczekiwanie na kontrolę żywości...");
    } catch (error) {
      stream?.getTracks().forEach((track) => track.stop());
      setBusy(false);
      setAddingEmployee(false);
      setStatus(errorMessage(error, "Nie udało się rozpocząć dodawania pracownika."));
    }
  }

  function startEditing(employee: Employee) {
    setEditingId(employee.employee_id);
    setEditNames({
      first_name: employee.first_name,
      last_name: employee.last_name,
    });
  }

  async function saveEmployee(employeeId: string) {
    const firstName = editNames.first_name.trim();
    const lastName = editNames.last_name.trim();
    if (firstName.length < 2 || lastName.length < 2) {
      setStatus("Imię i nazwisko muszą mieć co najmniej 2 znaki.");
      return;
    }
    setBusy(true);
    try {
      await employeeApi.update(employeeId, {
        first_name: firstName,
        last_name: lastName,
      });
      await refresh();
      setEditingId(null);
      setStatus(`Zaktualizowano dane pracownika ${employeeId}.`);
    } catch (error) {
      setStatus(errorMessage(error, "Nie udało się zaktualizować pracownika."));
    } finally {
      setBusy(false);
    }
  }

  async function generateEmployeePin(employee: Employee) {
    if (!window.confirm(
      `Wygenerować nowy PIN dla ${employee.first_name} ${employee.last_name}? Dotychczasowy PIN przestanie działać.`,
    )) return;
    setBusy(true);
    try {
      await employeeApi.regeneratePin(employee.employee_id);
      await refresh();
      setVisiblePins((current) => new Set(current).add(employee.employee_id));
      setStatus(`Wygenerowano nowy PIN dla pracownika ${employee.employee_id}.`);
    } catch (error) {
      setStatus(errorMessage(error, "Nie udało się wygenerować nowego PIN-u."));
    } finally {
      setBusy(false);
    }
  }

  async function deleteEmployee(employee: Employee) {
    if (!window.confirm(
      `Usunąć pracownika ${employee.first_name} ${employee.last_name} (${employee.employee_id}) oraz jego profil twarzy?`,
    )) return;
    setBusy(true);
    try {
      await employeeApi.remove(employee.employee_id);
      await refresh();
      setStatus(`Usunięto pracownika ${employee.employee_id} i jego profil twarzy.`);
    } catch (error) {
      setStatus(errorMessage(error, "Nie udało się usunąć pracownika."));
    } finally {
      setBusy(false);
    }
  }

  if (!ready) {
    return (
      <main className="container py-5">
      <section className="card p-4"><h1>{status}</h1></section>
      </main>
    );
  }

  return (
    <main className="container-xxl py-5">
      <header className="d-flex flex-column flex-md-row align-items-stretch align-items-md-center justify-content-between gap-4 mb-5">
        <div>
          <span className="small fw-semibold text-uppercase text-body-secondary">
            PANEL ADMINISTRATORA
          </span>
          <h1 className="mb-0">Pracownicy</h1>
        </div>
        <div className="d-flex flex-wrap justify-content-start justify-content-md-end gap-2">
          <Link className="btn btn-outline-secondary" href="/">Strona główna</Link>
          <button className="btn btn-outline-secondary" type="button" onClick={logout} disabled={busy}>
            Wyloguj
          </button>
        </div>
      </header>

      <section className="row g-4">
        <form className="card p-4 p-md-5 h-100 col-12 col-lg-5" onSubmit={addEmployee}>
          <span className="small fw-bold text-uppercase text-info mb-2">NOWY PRACOWNIK</span>
          <h2 className="mb-4">Dodaj pracownika</h2>
          {cameraStream && (
            <div className="mb-3 d-grid gap-2">
              <div className="ratio ratio-4x3">
                <video
                  ref={videoRef}
                  className="w-100 h-100 object-fit-cover rounded"
                  autoPlay
                  muted
                  playsInline
                  aria-label="Podgląd kamery podczas rejestracji twarzy"
                />
              </div>
              <button
                className="btn btn-outline-secondary"
                type="button"
                onClick={cancelEnrollment}
                disabled={!enrollmentId}
              >
                Anuluj zbieranie zdjęć
              </button>
            </div>
          )}
          <div className="row g-3">
            <label className="form-label fw-semibold small mb-2 col-12 col-md-6">
              Imię
              <input
                className="form-control mb-3"
                type="text"
                autoComplete="given-name"
                value={form.first_name}
                onChange={(event) => setForm({ ...form, first_name: event.target.value })}
                minLength={2}
                maxLength={100}
                required
                disabled={busy}
              />
            </label>
            <label className="form-label fw-semibold small mb-2 col-12 col-md-6">
              Nazwisko
              <input
                className="form-control mb-3"
                type="text"
                autoComplete="family-name"
                value={form.last_name}
                onChange={(event) => setForm({ ...form, last_name: event.target.value })}
                minLength={2}
                maxLength={100}
                required
                disabled={busy}
              />
            </label>
          </div>
          <div className="form-text mb-3">
            PIN dostępu zostanie wygenerowany automatycznie i będzie miał 3–4 cyfry.
          </div>
          <button className="btn btn-primary align-self-start" type="submit" disabled={busy}>
            {busy ? "Przetwarzanie..." : "Dodaj i zbierz zdjęcia"}
          </button>
          {addingEmployee && (
            <div className="d-flex align-items-center gap-2 mt-3 text-body-secondary" role="status" aria-live="polite">
              <span className="spinner-border spinner-border-sm" aria-hidden="true" />
              <span>{status}</span>
            </div>
          )}
        </form>

        <section className="card p-0 overflow-hidden col-12 col-lg-7">
          <div className="d-flex align-items-center justify-content-between gap-3 p-4 border-bottom">
            <div>
              <span className="small fw-bold text-uppercase text-info">EWIDENCJA</span>
              <h2 className="mb-0">Pracownicy</h2>
            </div>
            <span className="badge rounded-pill text-bg-secondary fs-6">{employees.length}</span>
          </div>
          <div className="table-responsive">
            <table className="table table-hover align-middle mb-0">
              <thead>
                <tr><th>ID</th><th>Imię i nazwisko</th><th>PIN</th><th>Akcja</th></tr>
              </thead>
              <tbody>
                {employees.map((employee) => (
                  <tr key={employee.employee_id}>
                    <td className="font-monospace">{employee.employee_id}</td>
                    <td>
                      {editingId === employee.employee_id ? (
                        <div className="d-flex flex-column gap-2" style={{ minWidth: 220 }}>
                          <input
                            className="form-control form-control-sm"
                            value={editNames.first_name}
                            onChange={(event) => setEditNames((current) => ({
                              ...current,
                              first_name: event.target.value,
                            }))}
                            minLength={2}
                            maxLength={100}
                            disabled={busy}
                            aria-label="Imię"
                          />
                          <input
                            className="form-control form-control-sm"
                            value={editNames.last_name}
                            onChange={(event) => setEditNames((current) => ({
                              ...current,
                              last_name: event.target.value,
                            }))}
                            minLength={2}
                            maxLength={100}
                            disabled={busy}
                            aria-label="Nazwisko"
                          />
                        </div>
                      ) : (
                        <>{employee.first_name} {employee.last_name}</>
                      )}
                    </td>
                    <td>
                      <div className="d-flex align-items-center gap-2">
                        <span className="font-monospace">
                          {visiblePins.has(employee.employee_id)
                            ? employee.pin || "—"
                            : "•••"}
                        </span>
                        <button
                          className="btn btn-outline-secondary btn-sm"
                          type="button"
                          onClick={() => setVisiblePins((current) => {
                            const next = new Set(current);
                            if (next.has(employee.employee_id)) {
                              next.delete(employee.employee_id);
                            } else {
                              next.add(employee.employee_id);
                            }
                            return next;
                          })}
                          disabled={!employee.pin}
                        >
                          {visiblePins.has(employee.employee_id) ? "Ukryj" : "Pokaż"}
                        </button>
                      </div>
                    </td>
                    <td>
                      {editingId === employee.employee_id ? (
                        <div className="d-flex gap-2">
                          <button
                            className="btn btn-outline-warning btn-sm"
                            type="button"
                            onClick={() => void generateEmployeePin(employee)}
                            disabled={busy}
                          >
                            Wygeneruj nowy PIN
                          </button>
                          <button
                            className="btn btn-primary btn-sm"
                            type="button"
                            onClick={() => void saveEmployee(employee.employee_id)}
                            disabled={busy}
                          >
                            Zapisz
                          </button>
                          <button
                            className="btn btn-outline-secondary btn-sm"
                            type="button"
                            onClick={() => setEditingId(null)}
                            disabled={busy}
                          >
                            Anuluj
                          </button>
                        </div>
                      ) : (
                        <div className="d-flex gap-2">
                          <button
                            className="btn btn-outline-primary btn-sm"
                            type="button"
                            onClick={() => startEditing(employee)}
                            disabled={busy}
                            aria-label={`Edytuj ${employee.first_name} ${employee.last_name}`}
                          >
                            Edytuj
                          </button>
                          <button
                            className="btn btn-outline-warning btn-sm"
                            type="button"
                            onClick={() => void generateEmployeePin(employee)}
                            disabled={busy}
                          >
                            Wygeneruj nowy PIN
                          </button>
                          <button
                            className="btn btn-outline-danger btn-sm"
                            type="button"
                            onClick={() => deleteEmployee(employee)}
                            disabled={busy}
                            aria-label={`Usuń ${employee.first_name} ${employee.last_name}`}
                          >
                            Usuń
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
                {employees.length === 0 && (
                  <tr>
                    <td colSpan={4} className="text-center text-body-secondary py-5">
                      Brak pracowników w bazie.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      </section>

    </main>
  );
}
