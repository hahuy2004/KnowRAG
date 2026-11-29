import { randomUUID } from "node:crypto";
import { NextResponse } from "next/server";
import { readSystemStatus } from "@/lib/backend";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET() {
  try {
    const snapshot = await readSystemStatus();
    return NextResponse.json(snapshot, {
      headers: { "Cache-Control": "no-store", "X-Request-ID": snapshot.request_id }
    });
  } catch {
    const requestId = randomUUID();
    return NextResponse.json(
      { error: { code: "invalid_server_configuration", message: "Cấu hình kết nối chưa hợp lệ.", request_id: requestId } },
      { status: 500, headers: { "Cache-Control": "no-store", "X-Request-ID": requestId } }
    );
  }
}
