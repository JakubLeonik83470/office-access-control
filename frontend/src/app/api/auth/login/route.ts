import { NextResponse } from "next/server";
import {
  ADMIN_SESSION_COOKIE,
  backendErrorResponse,
  backendRequest,
} from "@/lib/backend";

const SESSION_TTL_SECONDS = 8 * 60 * 60;

export async function POST(request: Request) {
  try {
    const session = await backendRequest("/auth/login", "POST", await request.json());
    if (
      typeof session.username !== "string"
      || typeof session.token !== "string"
      || typeof session.expires_in !== "number"
      || !Number.isFinite(session.expires_in)
    ) {
      throw new Error("Backend zwrócił nieprawidłowe dane sesji administratora.");
    }
    const response = NextResponse.json({ username: session.username });
    response.cookies.set(ADMIN_SESSION_COOKIE, session.token, {
      httpOnly: true,
      sameSite: "strict",
      secure: process.env.NODE_ENV === "production",
      path: "/",
      maxAge: session.expires_in || SESSION_TTL_SECONDS,
    });
    return response;
  } catch (error) {
    return backendErrorResponse(error);
  }
}
