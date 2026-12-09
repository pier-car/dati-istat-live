import { describe, expect, it } from "vitest";
import middleware, { authorized, config } from "../middleware";

const basic = (user: string, pass: string) => `Basic ${btoa(`${user}:${pass}`)}`;

describe("middleware /social/", () => {
  it("protegge solo la pagina di lavoro, non immagini e manifest", () => {
    expect(config.matcher).toContain("/social/");
    expect(config.matcher.some((m) => m.includes(".jpg") || m.includes("latest"))).toBe(false);
  });

  it("nega senza password configurata, senza credenziali o con password sbagliata", () => {
    expect(authorized(basic("io", "x"), undefined)).toBe(false);
    expect(authorized(null, "segreta")).toBe(false);
    expect(authorized("Basic !!!", "segreta")).toBe(false);
    expect(authorized(basic("io", "segret"), "segreta")).toBe(false);
    expect(authorized(basic("io", "segreta2"), "segreta")).toBe(false);
  });

  it("accetta la password giusta (nome utente qualsiasi, anche con ':' nella password)", () => {
    expect(authorized(basic("io", "segreta"), "segreta")).toBe(true);
    expect(authorized(basic("", "a:b"), "a:b")).toBe(true);
  });

  it("risponde 401 con richiesta di login, o lascia passare", () => {
    const prev = process.env.SOCIAL_PASSWORD;
    process.env.SOCIAL_PASSWORD = "segreta";
    try {
      const no = middleware(new Request("https://x.test/social/"));
      expect(no.status).toBe(401);
      expect(no.headers.get("WWW-Authenticate")).toMatch(/^Basic /);
      const ok = middleware(new Request("https://x.test/social/", { headers: { authorization: basic("io", "segreta") } }));
      expect(ok.headers.get("x-middleware-next")).toBe("1");
    } finally {
      process.env.SOCIAL_PASSWORD = prev;
    }
  });
});
