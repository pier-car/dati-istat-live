import { describe, expect, it } from "vitest";
import { clamp, easeInOut, easeOut, seg } from "../src/viz/charts";
import { ramp } from "../src/viz/theme";

describe("primitive di animazione", () => {
  it("seg e easing ai bordi", () => {
    expect(seg(0.5, 0, 1)).toBe(0.5);
    expect(seg(-1, 0, 1)).toBe(0);
    expect(easeOut(1)).toBe(1);
    expect(easeInOut(0)).toBe(0);
    expect(clamp(5)).toBe(1);
  });
  it("rampa colori agli estremi", () => {
    expect(ramp(["#000000", "#ffffff"], 0)).toBe("rgb(0,0,0)");
    expect(ramp(["#000000", "#ffffff"], 1)).toBe("rgb(255,255,255)");
  });
});
