import { NextResponse } from "next/server";
import { backendErrorResponse, backendRequest } from "@/lib/backend";

export async function POST(_request: Request) {
  try {
    return NextResponse.json(
      await backendRequest("/recognition/scan", "POST"),
      { status: 202 },
    );
  } catch (error) {
    return backendErrorResponse(error);
  }
}
