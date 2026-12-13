"use client";

import { useEffect, useState } from "react";

type LegalDocument = {
  name: string;
  href: string;
};

function isLegalDocuments(value: unknown): value is LegalDocument[] {
  return Array.isArray(value) && value.every((document) => (
    typeof document === "object"
    && document !== null
    && "name" in document
    && typeof document.name === "string"
    && "href" in document
    && typeof document.href === "string"
  ));
}

export default function LegalDocumentsFooter() {
  const [documents, setDocuments] = useState<LegalDocument[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/legal-documents", { cache: "no-store", signal: controller.signal })
      .then(async (response) => {
        const payload: unknown = await response.json();
        if (
          !response.ok
          || typeof payload !== "object"
          || payload === null
          || !("documents" in payload)
        ) {
          throw new Error("Nie udało się wczytać dokumentów prawnych.");
        }
        const result = payload.documents;
        if (!isLegalDocuments(result)) {
          throw new Error("Serwer zwrócił nieprawidłową listę dokumentów prawnych.");
        }
        setDocuments(result);
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setError(cause instanceof Error ? cause.message : "Nie udało się wczytać dokumentów prawnych.");
      });

    return () => controller.abort();
  }, []);

  return (
    <footer
      className="position-fixed bottom-0 start-0 end-0 border-top bg-body text-body-secondary small"
      style={{ height: 48, zIndex: 1030 }}
    >
      <div className="container d-flex align-items-center gap-3 h-100">
        <span className="fw-semibold text-nowrap">DOKUMENTY:</span>
        {error ? (
          <span className="text-truncate" role="status">{error}</span>
        ) : documents.length > 0 ? (
          <nav
            aria-label="Dokumenty prawne"
            className="d-flex align-items-center gap-3"
            style={{ minWidth: 0, overflowX: "auto", overflowY: "hidden" }}
          >
            {documents.map((document) => {
              const label = document.name
                .replace(/\.pdf$/i, "")
                .replace(/[-_]+/g, " ")
                .trim()
                .toLocaleUpperCase("pl-PL");
              return (
                <a
                  className="text-nowrap"
                  href={document.href}
                  key={document.name}
                  target="_blank"
                  rel="noreferrer"
                  title={label}
                >
                  {label}
                </a>
              );
            })}
          </nav>
        ) : (
          <span>Brak dokumentów PDF.</span>
        )}
      </div>
    </footer>
  );
}
