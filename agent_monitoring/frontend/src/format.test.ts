import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { formatDateTime, formatDuration, relativeTime } from "./format";

const NOW = new Date("2026-01-01T12:00:00.000Z");

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(NOW);
});

afterEach(() => {
  vi.useRealTimers();
});

describe("relativeTime / formatDateTime", () => {
  it("returns the original string for an invalid ISO timestamp, never 'Invalid Date'", () => {
    expect(relativeTime("not-a-date")).toBe("not-a-date");
    expect(formatDateTime("not-a-date")).toBe("not-a-date");
  });

  it("falls back to an absolute timestamp for a negative delta (a clock-skewed future timestamp)", () => {
    const future = new Date(NOW.getTime() + 5000).toISOString();
    expect(relativeTime(future)).toBe(formatDateTime(future));
  });

  it("crosses the just-now/minutes, minutes/hours, hours/days and days/absolute boundaries", () => {
    const secondsAgo = (s: number) => new Date(NOW.getTime() - s * 1000).toISOString();

    expect(relativeTime(secondsAgo(44))).toBe("just now");
    expect(relativeTime(secondsAgo(45))).toBe("1m ago");

    expect(relativeTime(secondsAgo(59 * 60))).toBe("59m ago");
    expect(relativeTime(secondsAgo(60 * 60))).toBe("1h ago");

    expect(relativeTime(secondsAgo(23 * 60 * 60))).toBe("23h ago");
    expect(relativeTime(secondsAgo(24 * 60 * 60))).toBe("1d ago");

    expect(relativeTime(secondsAgo(6 * 24 * 60 * 60))).toBe("6d ago");
    const sevenDaysAgo = secondsAgo(7 * 24 * 60 * 60);
    expect(relativeTime(sevenDaysAgo)).toBe(formatDateTime(sevenDaysAgo));
  });
});

describe("formatDuration", () => {
  it("returns null when the end precedes the start (or either timestamp is invalid)", () => {
    const start = "2026-01-01T12:00:00.000Z";
    const end = "2026-01-01T11:59:00.000Z";
    expect(formatDuration(start, end)).toBeNull();
    expect(formatDuration(start, null)).toBeNull();
    expect(formatDuration(start, "not-a-date")).toBeNull();
  });

  it("formats seconds, minutes and hours", () => {
    const start = "2026-01-01T12:00:00.000Z";
    expect(formatDuration(start, "2026-01-01T12:00:45.000Z")).toBe("45s");
    expect(formatDuration(start, "2026-01-01T12:05:30.000Z")).toBe("5m 30s");
    expect(formatDuration(start, "2026-01-01T13:15:00.000Z")).toBe("1h 15m");
  });
});
