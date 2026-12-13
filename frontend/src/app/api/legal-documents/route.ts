import { readdir } from "node:fs/promises";
import path from "node:path";
import { NextResponse } from "next/server";
import { hasPdfSignature, isPdfFilename, legalDocumentsDirectory } from "@/lib/legal-documents";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const entries = await readdir(legalDocumentsDirectory, { withFileTypes: true });
    const documents: Array<{ name: string; href: string }> = [];
    for (const entry of entries) {
      if (!entry.isFile() || !isPdfFilename(entry.name)) continue;
      const filePath = path.join(legalDocumentsDirectory, entry.name);
      if (await hasPdfSignature(filePath)) {
        documents.push({
          name: entry.name,
          href: `/api/legal-documents/${encodeURIComponent(entry.name)}`,
        });
      }
    }
    documents.sort((first, second) => first.name.localeCompare(second.name, "pl"));
    return NextResponse.json({ documents });
  } catch (error) {
    console.error("Nie udało się odczytać katalogu dokumentów prawnych.", error);
    return NextResponse.json(
      { error: "Nie udało się wczytać dokumentów prawnych." },
      { status: 500 },
    );
  }
}
