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
        `/employees/${encodeURIComponent(id)}/pin`,
        "POST",
        undefined,
        request.cookies.get(ADMIN_SESSION_COOKIE)?.value,
      ),
    );
  } catch (error) {
    return backendErrorResponse(error);
  }
}
