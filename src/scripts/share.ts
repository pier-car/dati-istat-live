/** Barre di condivisione ([data-share]) e link delle singole card ([data-card-link]). */
function absolute(url?: string | null): string {
  if (!url) return location.href.split("#")[0];
  return new URL(url, location.origin).href;
}

async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

function flash(el: HTMLElement | null, msg: string) {
  if (!el) return;
  const orig = el.dataset.orig ?? el.textContent ?? "";
  el.dataset.orig = orig;
  el.textContent = msg;
  // etichetta nascosta (pulsante solo icona): la si mostra durante il messaggio
  const hidden = el.classList.contains("sr-only");
  const btn = el.closest<HTMLElement>(".btn");
  if (hidden) { el.classList.remove("sr-only"); btn?.classList.remove("square"); }
  setTimeout(() => {
    el.textContent = orig;
    if (hidden) { el.classList.add("sr-only"); btn?.classList.add("square"); }
  }, 1800);
}

/** Condivide titolo + link (menu di sistema), altrimenti copia il link. */
export async function shareLink(title: string, text: string, url: string, label: HTMLElement | null) {
  if (navigator.share) {
    await navigator.share({ title, text, url }).catch(() => undefined);
    return;
  }
  flash(label, (await copy(`${text}\n${url}`)) ? "Link copiato" : url);
}

document.querySelectorAll<HTMLElement>("[data-share]").forEach((bar) => {
  const { title = document.title, text = "" } = bar.dataset;
  const url = absolute(bar.dataset.url);
  const wa = bar.querySelector<HTMLAnchorElement>("[data-share-wa]");
  if (wa) wa.href = `https://wa.me/?text=${encodeURIComponent(`${text}\n\n${url}`)}`;
  bar.querySelector("[data-share-native]")?.addEventListener("click", () => shareLink(title, text, url, null));
  bar.querySelector("[data-share-copy]")?.addEventListener("click", async () => {
    flash(bar.querySelector("[data-copy-label]"), (await copy(url)) ? "Link copiato" : "Copia non riuscita");
  });
  if (!navigator.share) bar.querySelector<HTMLElement>("[data-share-native]")?.setAttribute("hidden", "");
});
