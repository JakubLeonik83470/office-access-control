import type { Metadata } from "next";
import "bootstrap/dist/css/bootstrap.min.css";
import LegalDocumentsFooter from "@/components/legal-documents-footer";

export const metadata: Metadata = {
  title: "Kontrola dostępu",
  description: "Panel kontroli dostępu pracowników",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="pl" data-bs-theme="dark">
      <body className="min-vh-100 pb-5">
        {children}
        <LegalDocumentsFooter />
      </body>
    </html>
  );
}
