import { NextRequest, NextResponse } from "next/server";
import {
  ADMIN_SESSION_COOKIE,
  backendErrorResponse,
  backendRequest,
} from "@/lib/backend";

export async function GET(request: NextRequest, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  try {
    return NextResponse.json(
      await backendRequest(
        `/employees/${encodeURIComponent(id)}/photos`,
        "GET",
        undefined,
        request.cookies.get(ADMIN_SESSION_COOKIE)?.value,
      ),
    );
  } catch (error) {
    return backendErrorResponse(error);
  }
}

export async function DELETE(
  request: NextRequest,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  try {
    return NextResponse.json(
      await backendRequest(
        `/employees/${encodeURIComponent(id)}/photos`,
        "DELETE",
        undefined,
        request.cookies.get(ADMIN_SESSION_COOKIE)?.value,
      ),
    );
  } catch (error) {
    return backendErrorResponse(error);
  }
}
