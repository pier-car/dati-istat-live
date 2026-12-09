/**
 * Vercel Routing Middleware: protegge con password (HTTP Basic) SOLO la pagina di lavoro
 * /social/ (pubblicazione manuale del post Instagram). Tutto il resto del sito, comprese le
 * immagini /social/<data>/*.jpg e /social/latest.json che servono a Instagram, resta pubblico.
 *
 * Password: variabile d'ambiente SOCIAL_PASSWORD nel progetto Vercel (nome utente qualsiasi).
 * Senza variabile la pagina resta chiusa: in caso di dubbio si nega, non si apre.
 */
export const config = {
  matcher: ["/social", "/social/", "/social/index.html", "/social/index"],
};

/** Confronto a tempo costante: non rivela quanti caratteri iniziali sono giusti. */
function same(a: string, b: string): boolean {
  let diff = a.length ^ b.length;
  for (let i = 0; i < Math.max(a.length, b.length); i++) diff |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0);
  return diff === 0;
}

export function authorized(header: string | null, password: string | undefined): boolean {
  if (!password || !header?.startsWith("Basic ")) return false;
  let decoded = "";
  try {
    decoded = atob(header.slice(6).trim());
  } catch {
    return false;
  }
  const sep = decoded.indexOf(":");
  return sep >= 0 && same(decoded.slice(sep + 1), password);
}

export default function middleware(request: Request): Response {
  if (authorized(request.headers.get("authorization"), process.env.SOCIAL_PASSWORD)) {
    // prosegui verso la pagina statica (equivale a next() di @vercel/functions)
    return new Response(null, { headers: { "x-middleware-next": "1" } });
  }
  return new Response("Accesso riservato.", {
    status: 401,
    headers: {
      "WWW-Authenticate": 'Basic realm="Istante - post del giorno", charset="UTF-8"',
      "Cache-Control": "no-store",
      "X-Robots-Tag": "noindex",
    },
  });
}
