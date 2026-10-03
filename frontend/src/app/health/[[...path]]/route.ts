import { notFound } from "next/navigation";

import { handle } from "@/lib/proxy/handler";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

// /health/* solo se reenvía en dev (página de diagnóstico); en pro es un 404 del propio frontend
function guarded(request: Request): Promise<Response> {
  if (process.env.NEXT_PUBLIC_ENABLE_DIAGNOSTICS !== "true") notFound();
  return handle(request);
}

export const GET = guarded;
export const HEAD = guarded;
