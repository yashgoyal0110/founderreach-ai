import { NextResponse, type NextRequest } from "next/server";

/**
 * Security guard: Kestrel uses zero Next.js Server Actions (all API calls go to FastAPI /api/v1/*).
 * Reject any request attempting to invoke Next.js Server Actions or React Flight action deserialization.
 */
export function middleware(request: NextRequest) {
  if (
    request.headers.has("next-action") ||
    request.headers.has("rsc-action-id") ||
    request.headers.has("x-nextjs-action")
  ) {
    return new NextResponse("Forbidden", { status: 403 });
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/:path*"],
};
