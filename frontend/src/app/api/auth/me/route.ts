import { NextRequest, NextResponse } from "next/server";
import {
  ADMIN_SESSION_COOKIE,
  backendErrorResponse,
  backendRequest,
} from "@/lib/backend";

export async function GET(request: NextRequest) {
  const token = request.cookies.get(ADMIN_SESSION_COOKIE)?.value;
  if (!token) {
    return NextResponse.json({ error: "Wymagane logowanie administratora." }, { status: 401 });
  }

  try {
    return NextResponse.json(await backendRequest("/auth/me", "GET", undefined, token));
  } catch (error) {
    return backendErrorResponse(error);
  }
}
