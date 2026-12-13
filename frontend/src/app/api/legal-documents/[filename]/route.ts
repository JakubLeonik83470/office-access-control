import { readFile } from "node:fs/promises";
import path from "node:path";
import { NextResponse } from "next/server";
import {
  hasPdfSignature,
  isPdfFilename,
  legalDocumentsDirectory,
} from "@/lib/legal-documents";

export const dynamic = "force-dynamic";

export async function GET(
  _request: Request,
  context: { params: Promise<{ filename: string }> },
) {
  const { filename } = await context.params;
  if (!isPdfFilename(filename)) {
    return NextResponse.json({ error: "Nie znaleziono dokumentu PDF." }, { status: 404 });
  }

  const filePath = path.join(legalDocumentsDirectory, filename);
  try {
    if (!(await hasPdfSignature(filePath))) {
      return NextResponse.json({ error: "Nie znaleziono dokumentu PDF." }, { status: 404 });
    }
    const contents = await readFile(filePath);
    return new NextResponse(contents, {
      headers: {
        "Content-Type": "application/pdf",
        "Content-Disposition": `inline; filename*=UTF-8''${encodeURIComponent(filename)}`,
        "X-Content-Type-Options": "nosniff",
      },
    });
  } catch (error) {
    if (error instanceof Error && "code" in error && error.code === "ENOENT") {
      return NextResponse.json({ error: "Nie znaleziono dokumentu PDF." }, { status: 404 });
    }
    console.error("Nie udało się otworzyć dokumentu prawnego.", error);
    return NextResponse.json(
      { error: "Nie udało się otworzyć dokumentu prawnego." },
      { status: 500 },
    );
  }
}
