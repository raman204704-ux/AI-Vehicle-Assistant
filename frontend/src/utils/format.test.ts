import { describe, expect, it } from "vitest";

import { formatAmount, formatDate, parseUtcDate } from "./format";

describe("format utilities", () => {
  it("formats currency-like amounts without trailing decimals", () => {
    expect(formatAmount(0)).toBe("0");
    expect(formatAmount(12345.7)).toMatch(/12.?346/);
  });

  it("handles missing dates cleanly", () => {
    expect(formatDate(null)).toBe("Not set");
    expect(formatDate(undefined)).toBe("Not set");
    expect(formatDate("")).toBe("Not set");
  });

  it("formats ISO dates consistently", () => {
    const rendered = formatDate("2026-06-15");
    expect(rendered).toContain("2026");
    expect(rendered).toContain("15");
  });

  it("parses naive timestamps as UTC and preserves explicit offsets", () => {
    const naive = parseUtcDate("2026-12-30T05:00:00");
    const explicit = parseUtcDate("2026-12-30T05:00:00Z");
    const offset = parseUtcDate("2026-12-30T10:30:00+05:30");
    expect(naive).toBe(explicit);
    expect(offset).toBe(explicit);
    expect(Number.isNaN(parseUtcDate(null))).toBe(true);
    expect(Number.isNaN(parseUtcDate(""))).toBe(true);
  });
});
