import { NextRequest, NextResponse } from "next/server";
import {
  ADMIN_SESSION_COOKIE,
  backendErrorResponse,
  backendRequest,
} from "@/lib/backend";

export async function GET(request: NextRequest) {
  try {
    return NextResponse.json(await backendRequest(
      "/employees",
      "GET",
      undefined,
      request.cookies.get(ADMIN_SESSION_COOKIE)?.value,
    ));
  } catch (error) {
    return backendErrorResponse(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    return NextResponse.json(
      await backendRequest(
        "/employees",
        "POST",
        await request.json(),
        request.cookies.get(ADMIN_SESSION_COOKIE)?.value,
      ),
      { status: 202 },
    );
  } catch (error) {
    return backendErrorResponse(error);
  }
}
