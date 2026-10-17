import { NextResponse, type NextRequest } from "next/server";

import { buildCsp, generateNonce } from "@/lib/security/csp";

/** Next 16 `proxy` (antes middleware): CSP con nonce por petición (spec 04, RN-10). */
export function proxy(request: NextRequest) {
  // /diagnostics solo existe si se construyó con NEXT_PUBLIC_ENABLE_DIAGNOSTICS=true. Se corta aquí
  // para devolver un 404 REAL (con la página en streaming, `notFound()` daría un 200 "blando").
  if (
    process.env.NEXT_PUBLIC_ENABLE_DIAGNOSTICS !== "true" &&
    /^\/diagnostics(\/|$)/.test(request.nextUrl.pathname)
  ) {
    return NextResponse.rewrite(new URL("/no-existe", request.url), { status: 404 });
  }
  const nonce = generateNonce();
  // El script de terceros (Turnstile) solo se permite en la pantalla de registro (spec 03c)
  const captcha = request.nextUrl.pathname === "/register";
  // El iframe de Google Maps solo se permite en la pantalla del presupuesto (spec 11b)
  const providersMap = /^\/moves\/[^/]+\/budget\/?$/.test(request.nextUrl.pathname);
  const csp = buildCsp({ nonce, dev: process.env.NODE_ENV !== "production", captcha, providersMap });

  // Next lee el nonce de la CSP de la PETICIÓN y lo aplica a sus scripts
  const headers = new Headers(request.headers);
  headers.set("content-security-policy", csp);
  headers.set("x-nonce", nonce);

  const response = NextResponse.next({ request: { headers } });
  response.headers.set("content-security-policy", csp);
  return response;
}

export const config = {
  // Ni la API (proxy a la API), ni los estáticos, las imágenes de public/ ni el icono necesitan nonce
  matcher: [{ source: "/((?!api/|health|_next/static|_next/image|images/|favicon.ico|icon.png|apple-icon.png).*)" }],
};
