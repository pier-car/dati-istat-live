/** Filtro per area nella pagina Temi: mostra solo i gruppi dell'area scelta (stato nell'URL, ?area=). */
const box = document.querySelector<HTMLElement>("[data-chips]");
if (box) {
  const chips = Array.from(box.querySelectorAll<HTMLButtonElement>("button[data-cat]"));
  const groups = Array.from(document.querySelectorAll<HTMLElement>("[data-cat-group]"));
  const apply = (cat: string, push: boolean) => {
    if (!chips.some((c) => c.dataset.cat === cat)) cat = "tutti";
    chips.forEach((c) => c.setAttribute("aria-pressed", String(c.dataset.cat === cat)));
    groups.forEach((g) => { g.hidden = cat !== "tutti" && g.dataset.catGroup !== cat; });
    if (push) {
      const url = new URL(location.href);
      if (cat === "tutti") url.searchParams.delete("area"); else url.searchParams.set("area", cat);
      history.replaceState(null, "", url);
    }
    // i canvas nascosti hanno dimensione 0: si ridisegnano quando tornano visibili
    window.dispatchEvent(new Event("resize"));
  };
  chips.forEach((c) => c.addEventListener("click", () => apply(c.dataset.cat || "tutti", true)));
  apply(new URL(location.href).searchParams.get("area") || "tutti", false);
}
