import { open } from "node:fs/promises";
import path from "node:path";

export const legalDocumentsDirectory = path.join(process.cwd(), "legal-documents");

export function isPdfFilename(filename: string) {
  return path.basename(filename) === filename && /\.pdf$/i.test(filename);
}

export async function hasPdfSignature(filePath: string) {
  const file = await open(filePath, "r");
  try {
    const signature = Buffer.alloc(5);
    const { bytesRead } = await file.read(signature, 0, signature.length, 0);
    return bytesRead === signature.length && signature.toString("ascii") === "%PDF-";
  } finally {
    await file.close();
  }
}
