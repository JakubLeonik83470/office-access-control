"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { recognitionApi } from "@/lib/api";
import { captureFrame } from "@/lib/capture-frame";
import type { FaceScanJob } from "@/lib/models/employee";

type Notice = {
  text: string;
  tone: "error" | "neutral";
};

type AccessOutcome = {
  allowed: boolean;
  employee?: FaceScanJob["employee"];
};

function errorMessage(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}

function scanResult(job: FaceScanJob): AccessOutcome {
  if (job.status === "completed" && job.allowed && job.employee) {
    return { allowed: true, employee: job.employee };
  }
  return { allowed: false };
}

export default function AccessDashboard() {
  const [busy, setBusy] = useState(false);
  const [cameraStream, setCameraStream] = useState<MediaStream | null>(null);
  const [scanActive, setScanActive] = useState(false);
  const [scanId, setScanId] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [outcome, setOutcome] = useState<AccessOutcome | null>(null);
  const [pin, setPin] = useState("");
  const [pinError, setPinError] = useState("");
  const pollTimer = useRef<number | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const pinInputRef = useRef<HTMLInputElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const scanIdRef = useRef<string | null>(null);
  const pinSubmissionRef = useRef(false);

  const stopCamera = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setCameraStream(null);
  }, []);

  const closeCamera = useCallback(() => {
    stopCamera();
    setScanActive(false);
  }, [stopCamera]);

  useEffect(() => {
    if (!videoRef.current || !cameraStream) return;
    videoRef.current.srcObject = cameraStream;
    void videoRef.current.play().catch((error: unknown) => {
      const message = errorMessage(error, "Nie udało się uruchomić kamery.");
      setNotice({ text: message, tone: "error" });
    });
  }, [cameraStream]);

  const pollFaceScan = useCallback(async (scanId: string) => {
    pollTimer.current = null;
    try {
      const job = await recognitionApi.scanStatus(scanId);
      if (job.status === "scanning") {
        setNotice({
          text: "Mrugnięcie wykryte. Weryfikuję twarz...",
          tone: "neutral",
        });
        pollTimer.current = window.setTimeout(() => {
          void pollFaceScan(scanId);
        }, 100);
        return;
      }
      closeCamera();
      setOutcome(scanResult(job));
      setNotice(null);
      setBusy(false);
    } catch (error) {
      closeCamera();
      setNotice({
        text: errorMessage(error, "Nie udało się sprawdzić wyniku skanowania."),
        tone: "error",
      });
      setBusy(false);
    }
  }, [closeCamera]);

  useEffect(() => {
    if (!cameraStream || !scanActive || !scanId) return;
    const activeScanId = scanId;
    const controller = new AbortController();
    let active = true;
    let animationFrame = 0;
    let lastSentAt = 0;
    let sendingFrame = false;
    let lastStage = "";

    function sendNextFrame(timestamp: number) {
      if (!active) return;
      const video = videoRef.current;
      if (
        !sendingFrame
        && video
        && video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA
        && video.videoWidth > 0
        && timestamp - lastSentAt >= 50
      ) {
        sendingFrame = true;
        lastSentAt = timestamp;
        void captureFrame(video)
          .then((image) => recognitionApi.sendScanFrame(activeScanId, image, controller.signal))
          .then((response) => {
            if (!active) return;
            if (response.status === "scanning") {
              active = false;
              scanIdRef.current = null;
              setScanId(null);
              setBusy(true);
              setNotice({ text: "Mrugnięcie wykryte. Weryfikuję twarz...", tone: "neutral" });
              stopCamera();
              pollTimer.current = window.setTimeout(() => {
                void pollFaceScan(activeScanId);
              }, 100);
              return;
            }
            if (response.stage !== lastStage) {
              const messages: Record<string, string> = {
                "waiting-for-face": "Ustaw twarz w kadrze.",
                "waiting-for-open-eyes": "Twarz wykryta. Patrz w kamerę.",
                "waiting-for-blink": "Mrugnij wyraźnie raz, patrząc w kamerę.",
                "waiting-for-reopen": "Mrugnięcie zauważone — otwórz oczy.",
              };
              setNotice({
                text: messages[response.stage] || "Trwa kontrola mrugnięcia...",
                tone: "neutral",
              });
              lastStage = response.stage;
            }
          })
          .catch((error: unknown) => {
            if (!active) return;
            active = false;
            scanIdRef.current = null;
            setScanId(null);
            setBusy(false);
            setNotice({
              text: errorMessage(error, "Nie udało się przetworzyć obrazu z kamery."),
              tone: "error",
            });
            closeCamera();
          })
          .finally(() => {
            sendingFrame = false;
            if (active) {
              animationFrame = window.requestAnimationFrame(sendNextFrame);
            }
          });
      } else {
        animationFrame = window.requestAnimationFrame(sendNextFrame);
      }
    }

    setNotice({ text: "Ustaw twarz w kadrze.", tone: "neutral" });
    animationFrame = window.requestAnimationFrame(sendNextFrame);
    return () => {
      active = false;
      controller.abort();
      window.cancelAnimationFrame(animationFrame);
    };
  }, [cameraStream, closeCamera, pollFaceScan, scanActive, scanId, stopCamera]);

  useEffect(() => () => {
    if (pollTimer.current !== null) window.clearTimeout(pollTimer.current);
    streamRef.current?.getTracks().forEach((track) => track.stop());
    const activeScanId = scanIdRef.current;
    if (activeScanId) {
      scanIdRef.current = null;
      void recognitionApi.cancelScan(activeScanId).catch((error: unknown) => {
        console.error("Nie udało się anulować skanowania po zamknięciu strony.", error);
      });
    }
  }, []);

  async function scanFace() {
    setOutcome(null);
    setPinError("");
    setBusy(true);
    setNotice({ text: "Przygotowuję skanowanie twarzy...", tone: "neutral" });
    setScanActive(true);
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error("Ta przeglądarka nie obsługuje dostępu do kamery.");
      }
      const [cameraResult, scanResult] = await Promise.allSettled([
        navigator.mediaDevices.getUserMedia({
          audio: false,
          video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } },
        }),
        recognitionApi.startScan(),
      ]);

      if (cameraResult.status === "rejected") {
        if (scanResult.status === "fulfilled") {
          try {
            await recognitionApi.cancelScan(scanResult.value.scan_id);
          } catch (error) {
            console.error("Nie udało się anulować skanowania po błędzie przygotowania.", error);
          }
        }
        throw cameraResult.reason;
      }
      if (scanResult.status === "rejected") {
        cameraResult.value.getTracks().forEach((track) => track.stop());
        throw scanResult.reason;
      }

      const stream = cameraResult.value;
      const scan = scanResult.value;
      scanIdRef.current = scan.scan_id;
      setScanId(scan.scan_id);
      streamRef.current = stream;
      setCameraStream(stream);
    } catch (error) {
      const message = error instanceof Error && error.name === "NotAllowedError"
        ? "Brak zgody na kamerę. Zezwól tej stronie na dostęp do kamery i spróbuj ponownie."
        : errorMessage(error, "Nie udało się uruchomić kamery.");
      setNotice({ text: message, tone: "error" });
      setScanActive(false);
    } finally {
      setBusy(false);
    }
  }

  async function cancelCamera() {
    const activeScanId = scanIdRef.current;
    scanIdRef.current = null;
    setScanId(null);
    if (!activeScanId) {
      setBusy(false);
      closeCamera();
      setNotice(null);
      return;
    }
    try {
      const result = await recognitionApi.cancelScan(activeScanId);
      if (result.cancelled) {
        setBusy(false);
        closeCamera();
        setNotice(null);
      } else if (result.status) {
        setBusy(true);
        setNotice({ text: "Kończę weryfikację twarzy...", tone: "neutral" });
        pollTimer.current = window.setTimeout(() => {
          void pollFaceScan(activeScanId);
        }, 100);
      }
    } catch (error) {
      setNotice({
        text: errorMessage(error, "Nie udało się anulować skanowania."),
        tone: "error",
      });
    }
  }

  async function submitPin(value: string) {
    if (pinSubmissionRef.current) return;
    pinSubmissionRef.current = true;
    setBusy(true);
    setOutcome(null);
    setPinError("");
    try {
      const result = await recognitionApi.verifyPin(value);
      if (result.allowed && result.employee) {
        setPin("");
        setOutcome({ allowed: true, employee: result.employee });
      } else {
        setPinError("Nieprawidłowy PIN.");
        setPin("");
        window.requestAnimationFrame(() => pinInputRef.current?.focus());
      }
    } catch (error) {
      setPinError(errorMessage(error, "Nie udało się sprawdzić PIN-u."));
      setPin("");
      window.requestAnimationFrame(() => pinInputRef.current?.focus());
    } finally {
      pinSubmissionRef.current = false;
      setBusy(false);
    }
  }

  function updatePin(value: string) {
    const digits = value.replace(/\D/g, "").slice(0, 4);
    setPin(digits);
    setPinError("");
    setOutcome(null);
  }

  return (
    <main className="container py-5">
      <header className="d-flex flex-column flex-sm-row align-items-stretch align-items-sm-center justify-content-between gap-4 mb-5">
        <div>
          <span className="small fw-semibold text-uppercase text-body-secondary">
            SYSTEM BEZPIECZEŃSTWA
          </span>
          <h1 className="mb-0">Kontrola dostępu</h1>
        </div>
        <Link className="btn btn-outline-secondary btn-sm align-self-start align-self-sm-auto" href="/login">
          Panel administratora
        </Link>
      </header>

      {scanActive && (
        <section
          className="card text-center p-4 p-md-5 mx-auto mb-5 col-12 col-md-10 col-lg-8"
          aria-labelledby="scan-panel-title"
        >
          <video
            ref={videoRef}
            className="visually-hidden"
            autoPlay
            muted
            playsInline
            aria-hidden="true"
          />
          <div className="spinner-border text-info mx-auto mb-4" role="status">
            <span className="visually-hidden">Trwa skanowanie twarzy</span>
          </div>
          <span className="small fw-bold text-uppercase text-info">SKANOWANIE TWARZY</span>
            <h2 id="scan-panel-title" className="mt-2 mb-2">
              {notice?.text || "Ustaw twarz w kadrze"}
            </h2>
            <p className="text-body-secondary mb-4" role="status" aria-live="polite">
              {notice?.text.includes("Mrugnij")
                ? "Mrugnij wyraźnie raz, patrząc prosto w kamerę."
                : notice?.text.includes("Mrugnięcie zauważone")
                  ? "Otwórz oczy, aby zakończyć kontrolę."
                  : notice?.text.includes("wykryte") || notice?.text.includes("Weryfikuję")
                    ? "Chwileczkę, sprawdzam dostęp."
                    : "Ustaw twarz przed kamerą i poczekaj na instrukcję."}
            </p>
            <button
              className="btn btn-secondary"
              type="button"
              onClick={cancelCamera}
              disabled={busy && !scanIdRef.current}
            >
              Anuluj
            </button>
        </section>
      )}

      {outcome && !scanActive && (
        <div
          className={`alert text-center mx-auto mb-3 py-4 col-12 col-md-10 col-lg-8 ${
            outcome.allowed ? "alert-success" : "alert-danger"
          }`}
          role="status"
          aria-live="assertive"
        >
          <div className="display-6 fw-bold">
            {outcome.allowed ? "Dostęp przyznany" : "Odmowa dostępu"}
          </div>
          {outcome.allowed && outcome.employee && (
            <div className="fs-4 mt-2 text-break">
              {outcome.employee.first_name} {outcome.employee.last_name}
              <span className="fs-5"> ({outcome.employee.employee_id})</span>
            </div>
          )}
        </div>
      )}

      <section className="card mx-auto col-12 col-md-10 col-lg-8">
        <div className="card-body p-4 p-md-5 text-center">
          <button
          className="btn btn-primary btn-lg w-100 fw-bold py-3 mb-2"
            type="button"
            onClick={scanFace}
            disabled={busy || scanActive}
          >
            Skanuj twarz
          </button>

          {!scanActive && (
            <div className="mt-5">
              <label className="form-label text-body-secondary mb-2" htmlFor="access-pin">
                Problemy ze skanowaniem? Wpisz PIN
              </label>
              <div className="row justify-content-center">
                <div className="col-12 col-md-8">
                  <input
                    ref={pinInputRef}
                    id="access-pin"
                    className={`form-control form-control-lg text-center ${
                      pinError ? "is-invalid" : ""
                    }`}
                    type="password"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    pattern="[0-9]{3,4}"
                    minLength={3}
                    maxLength={4}
                    value={pin}
                    onChange={(event) => updatePin(event.target.value)}
                    disabled={busy}
                    aria-describedby={pinError ? "pin-error" : undefined}
                    aria-label="PIN dostępu, 3–4 cyfry"
                  />
                  <button
                    className="btn btn-outline-primary mt-3"
                    type="button"
                    onClick={() => void submitPin(pin)}
                    disabled={busy || pin.length < 3}
                  >
                    Potwierdź PIN
                  </button>
                  {pinError && (
                    <div id="pin-error" className="invalid-feedback d-block">
                      {pinError}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {!scanActive && (
            <div className="small text-body-secondary mt-5">
              Problemy z dostępem? Zadzwoń: 58222123
            </div>
          )}

          {!scanActive && notice?.tone === "error" && (
            <div className="small text-danger mt-3" role="alert">{notice.text}</div>
          )}
        </div>
      </section>

    </main>
  );
}
