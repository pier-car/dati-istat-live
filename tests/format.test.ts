import { describe, expect, it } from "vitest";
import { fmtDate, fmtNum, fmtPeriod, niceTicks, tickDecimals } from "../src/lib/format";

describe("formattazione italiana", () => {
  it("raggruppa le migliaia anche sotto 10.000 e usa la virgola", () => {
    expect(fmtNum(1234.5, { d: 1 })).toBe("1.234,5");
    expect(fmtNum(58_934_177, { d: 1, div: 1e6, u: " mln" })).toBe("58,9 mln");
  });
  it("segno e meno tipografico", () => {
    expect(fmtNum(2.5, { d: 1, sign: true, u: "%" })).toBe("+2,5%");
    expect(fmtNum(-2.5, { d: 1 })).toBe("−2,5");
    expect(fmtNum(-0.01, { d: 1, sign: true })).toBe("0,0");
  });
  it("periodi e date", () => {
    expect(fmtPeriod("2024-03")).toBe("mar 2024");
    expect(fmtPeriod("2024-Q4")).toBe("IV trim. 2024");
    expect(fmtDate("2026-12-04")).toBe("4 dicembre 2026");
    expect(fmtDate("2026-01-01")).toBe("1° gennaio 2026");
  });
  it("tick puliti", () => {
    expect(niceTicks(0, 9.3, 4)).toEqual([0, 2, 4, 6, 8, 10]);
    expect(tickDecimals([0, 0.5, 1])).toBe(1);
  });
});
