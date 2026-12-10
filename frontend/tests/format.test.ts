import { describe, expect, it } from "vitest";
import { formatIstTimestamp } from "@/lib/format";

describe("formatIstTimestamp", () => {
  it("does not invent a time for date-only market timestamps", () => {
    expect(formatIstTimestamp("2026-12-10")).toBe("2026-12-10 (time unavailable)");
  });

  it("uses the supplied fallback for missing timestamps", () => {
    expect(formatIstTimestamp(null, "Time unavailable")).toBe("Time unavailable");
  });
});
