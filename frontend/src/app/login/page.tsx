"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { authApi } from "@/lib/api";

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Logowanie nie powiodło się.";
}

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");

  useEffect(() => {
    let active = true;
    authApi.me()
      .then(() => {
        if (active) router.replace("/admin");
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [router]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setStatus("");
    try {
      await authApi.login(username.trim(), password);
      setPassword("");
      router.replace("/admin");
    } catch (error) {
      setStatus(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="container py-5">
      <header className="d-flex flex-column flex-md-row align-items-stretch align-items-md-center justify-content-between gap-4">
        <div>
          <span className="small fw-semibold text-uppercase text-body-secondary">
            KONTROLA DOSTĘPU
          </span>
          <h1 className="mb-0">Logowanie administratora</h1>
        </div>
        <Link className="btn btn-outline-secondary align-self-start align-self-md-auto" href="/">
          Wróć do skanowania
        </Link>
      </header>
      <div className="row justify-content-center mt-5 pt-md-3">
        <div className="col-12 col-md-8 col-lg-5">
          <form className="card p-4 p-md-5" onSubmit={submit}>
            <span className="small fw-bold text-uppercase text-info mb-2">PANEL ADMINISTRATORA</span>
            <h2 className="mb-4">Zaloguj się</h2>
            <label className="form-label fw-semibold small mb-2">
              Login
              <input
                className="form-control mb-3"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                autoComplete="username"
                disabled={busy}
              />
            </label>
            <label className="form-label fw-semibold small mb-2">
              Hasło
              <input
                className="form-control mb-3"
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete="current-password"
                disabled={busy}
              />
            </label>
            <button
              className="btn btn-primary align-self-start"
              type="submit"
              disabled={busy || !username.trim() || !password}
            >
              {busy ? "Logowanie..." : "Zaloguj"}
            </button>
          </form>
          {status && <p className="alert alert-danger mt-3" role="alert">{status}</p>}
        </div>
      </div>
    </main>
  );
}
