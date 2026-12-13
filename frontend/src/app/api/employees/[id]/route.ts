import { NextRequest, NextResponse } from "next/server";
import {
  ADMIN_SESSION_COOKIE,
  backendErrorResponse,
  backendRequest,
} from "@/lib/backend";

export async function PUT(request: NextRequest, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  try {
    return NextResponse.json(
      await backendRequest(
        `/employees/${encodeURIComponent(id)}`,
        "PUT",
        await request.json(),
        request.cookies.get(ADMIN_SESSION_COOKIE)?.value,
      ),
    );
  } catch (error) {
    return backendErrorResponse(error);
  }
}

export async function DELETE(request: NextRequest, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  try {
    return NextResponse.json(
      await backendRequest(
        `/employees/${encodeURIComponent(id)}`,
        "DELETE",
        undefined,
        request.cookies.get(ADMIN_SESSION_COOKIE)?.value,
      ),
    );
  } catch (error) {
    return backendErrorResponse(error);
  }
}
