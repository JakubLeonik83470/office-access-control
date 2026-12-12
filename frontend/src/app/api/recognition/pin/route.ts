import { NextResponse } from "next/server";
import { backendErrorResponse, backendRequest } from "@/lib/backend";

export async function POST(request: Request) {
  try {
    return NextResponse.json(
      await backendRequest("/recognition/pin", "POST", await request.json()),
    );
  } catch (error) {
    return backendErrorResponse(error);
  }
}
