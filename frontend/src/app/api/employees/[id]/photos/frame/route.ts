import { NextRequest, NextResponse } from "next/server";
import {
  ADMIN_SESSION_COOKIE,
  backendErrorResponse,
  backendRequest,
} from "@/lib/backend";

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  try {
    return NextResponse.json(
      await backendRequest(
        `/employees/${encodeURIComponent(id)}/photos/frame`,
        "POST",
        await request.json(),
        request.cookies.get(ADMIN_SESSION_COOKIE)?.value,
        request.signal,
      ),
    );
  } catch (error) {
    return backendErrorResponse(error);
  }
}
