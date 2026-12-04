/** Percorso con il base path del sito (GitHub Pages può servire da /nome-repo/). */
export function u(p: string): string {
  const base = import.meta.env.BASE_URL.replace(/\/$/, "");
  return base + (p.startsWith("/") ? p : "/" + p);
}
