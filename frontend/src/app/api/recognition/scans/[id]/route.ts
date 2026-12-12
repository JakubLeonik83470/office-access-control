import { NextResponse } from "next/server";
import { backendErrorResponse, backendRequest } from "@/lib/backend";

export async function GET(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  try {
    return NextResponse.json(
      await backendRequest(
        `/recognition/scans/${encodeURIComponent(id)}`,
        "GET",
        undefined,
        undefined,
        request.signal,
      ),
    );
  } catch (error) {
    return backendErrorResponse(error);
  }
}

export async function POST(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  try {
    return NextResponse.json(
      await backendRequest(
        `/recognition/scans/${encodeURIComponent(id)}/frame`,
        "POST",
        await request.json(),
        undefined,
        request.signal,
      ),
    );
  } catch (error) {
    return backendErrorResponse(error);
  }
}

export async function DELETE(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  try {
    return NextResponse.json(
      await backendRequest(
        `/recognition/scans/${encodeURIComponent(id)}`,
        "DELETE",
        undefined,
        undefined,
        request.signal,
      ),
    );
  } catch (error) {
    return backendErrorResponse(error);
  }
}
