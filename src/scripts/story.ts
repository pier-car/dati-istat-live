/** Download e condivisione delle story: MP4 pre-generato se esiste, altrimenti WebM + PNG generati nel browser. */
import type { Card } from "../lib/types";
import { drawStory, STORY } from "../viz/scene";
import { baseUrl, loadFonts, themeFor } from "./runtime";

export interface StoryRef { card: Card; date: string; color: number }

const mediaUrl = (r: StoryRef, ext: "mp4" | "png") => baseUrl(`/stories/media/${r.date}/${r.card.id}.${ext}`);
const fileName = (r: StoryRef, ext: string) => `istante-${r.date}-${r.card.id}.${ext}`;

async function fetchBlob(url: string, type: string): Promise<Blob | null> {
  try {
    const res = await fetch(url, { cache: "force-cache" });
    if (!res.ok) return null;
    const b = await res.blob();
    return b.size > 1000 && (b.type.startsWith(type) || b.type === "" || b.type === "application/octet-stream") ? b : null;
  } catch {
    return null;
  }
}

function save(blob: Blob, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

export function storyCanvas(r: StoryRef, mode: "light" | "dark" = "dark"): { canvas: HTMLCanvasElement; draw: (t: number) => void } {
  const canvas = document.createElement("canvas");
  canvas.width = STORY.W;
  canvas.height = STORY.H;
  const ctx = canvas.getContext("2d")!;
  const th = themeFor(r.color, mode);
  return { canvas, draw: (t) => drawStory(ctx, r.card, t, th, r.date) };
}

export async function pngBlob(r: StoryRef): Promise<Blob> {
  const pre = await fetchBlob(mediaUrl(r, "png"), "image/png");
  if (pre) return pre;
  await loadFonts();
  const { canvas, draw } = storyCanvas(r);
  draw(STORY.FINAL);
  return new Promise((res) => canvas.toBlob((b) => res(b!), "image/png"));
}

/** Registra la story in tempo reale dal canvas (WebM, o MP4 se il browser lo supporta). */
async function recordInBrowser(r: StoryRef, onProgress: (p: number) => void): Promise<{ blob: Blob; ext: string } | null> {
  if (typeof MediaRecorder === "undefined") return null;
  await loadFonts();
  const { canvas, draw } = storyCanvas(r);
  draw(0);
  const types = ["video/mp4;codecs=avc1", "video/mp4", "video/webm;codecs=vp9", "video/webm"];
  const type = types.find((t) => MediaRecorder.isTypeSupported(t));
  if (!type) return null;
  const stream = canvas.captureStream(STORY.FPS);
  const rec = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: 8_000_000 });
  const chunks: Blob[] = [];
  rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
  const done = new Promise<void>((res) => (rec.onstop = () => res()));
  rec.start(250);
  const t0 = performance.now();
  await new Promise<void>((res) => {
    const tick = () => {
      const t = (performance.now() - t0) / 1000;
      draw(Math.min(t, STORY.D));
      onProgress(Math.min(1, t / STORY.D));
      if (t < STORY.D) requestAnimationFrame(tick);
      else res();
    };
    requestAnimationFrame(tick);
  });
  rec.stop();
  await done;
  return { blob: new Blob(chunks, { type: type.split(";")[0] }), ext: type.startsWith("video/mp4") ? "mp4" : "webm" };
}

export async function downloadStory(r: StoryRef, btn: HTMLButtonElement) {
  const label = btn.querySelector<HTMLElement>("[data-label]");
  const orig = label?.textContent ?? "";
  const set = (s: string) => label && (label.textContent = s);
  btn.disabled = true;
  try {
    const mp4 = await fetchBlob(mediaUrl(r, "mp4"), "video/mp4");
    if (mp4) {
      save(mp4, fileName(r, "mp4"));
      return;
    }
    set("Preparo il video…");
    const vid = await recordInBrowser(r, (p) => set(`Registro… ${Math.round(p * 100)}%`));
    if (vid) save(vid.blob, fileName(r, vid.ext));
    save(await pngBlob(r), fileName(r, "png"));
  } finally {
    set(orig);
    btn.disabled = false;
  }
}

export async function shareStory(r: StoryRef, btn: HTMLButtonElement) {
  btn.disabled = true;
  try {
    const mp4 = await fetchBlob(mediaUrl(r, "mp4"), "video/mp4");
    const file = mp4
      ? new File([mp4], fileName(r, "mp4"), { type: "video/mp4" })
      : new File([await pngBlob(r)], fileName(r, "png"), { type: "image/png" });
    const url = location.origin + baseUrl(`/temi/${r.card.theme}/#${r.card.id}`);
    const data: ShareData = { files: [file], title: r.card.title, text: `${r.card.title} — dati ISTAT rielaborati da Istante` };
    if (navigator.canShare?.(data)) {
      await navigator.share(data).catch(() => undefined);
    } else if (navigator.share) {
      await navigator.share({ title: r.card.title, text: data.text, url }).catch(() => undefined);
    } else {
      save(file, file.name);
    }
  } finally {
    btn.disabled = false;
  }
}
