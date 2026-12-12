import { NextRequest, NextResponse } from "next/server";
import {
  ADMIN_SESSION_COOKIE,
  backendErrorResponse,
  backendRequest,
} from "@/lib/backend";

export async function POST(request: NextRequest) {
  const token = request.cookies.get(ADMIN_SESSION_COOKIE)?.value;
  let response: NextResponse;

  if (token) {
    try {
      await backendRequest("/auth/logout", "POST", undefined, token);
      response = NextResponse.json({ logged_out: true });
    } catch (error) {
      response = backendErrorResponse(error);
    }
  } else {
    response = NextResponse.json({ logged_out: true });
  }

  response.cookies.set(ADMIN_SESSION_COOKIE, "", {
    httpOnly: true,
    sameSite: "strict",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: 0,
  });
  return response;
}
