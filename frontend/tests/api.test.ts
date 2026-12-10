import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";

function jsonResponse(value: unknown, status = 200) {
  return new Response(JSON.stringify(value), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("central API client", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("retries a transient GET once and returns the validated JSON object", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ detail: "temporary" }, 503))
      .mockResolvedValueOnce(jsonResponse({ status: "ok" }));

    await expect(api.health()).resolves.toMatchObject({ status: "ok" });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("does not retry a write request after a server error", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse({ detail: "write unavailable" }, 503)
    );

    await expect(api.loadFixtures()).rejects.toMatchObject({
      status: 503,
      message: "write unavailable",
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("rejects malformed or non-object success responses", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response("not json", {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );
    await expect(api.health()).rejects.toMatchObject({
      status: 502,
      message: "The backend returned invalid JSON.",
    });

    fetchMock.mockResolvedValueOnce(jsonResponse(["unexpected"]));
    await expect(api.health()).rejects.toMatchObject({
      status: 502,
      message: "The backend returned an unexpected response shape.",
    });
  });

  it("reports request timeouts explicitly", async () => {
    vi.useFakeTimers();
    fetchMock.mockImplementation(
      (_url: string, init: RequestInit) =>
        new Promise((_resolve, reject) => {
          init.signal?.addEventListener("abort", () => {
            reject(new DOMException("Aborted", "AbortError"));
          });
        })
    );

    const request = api.health();
    const assertion = expect(request).rejects.toMatchObject({
      status: 0,
      message: "The request timed out while waiting for the backend.",
    });
    await vi.advanceTimersByTimeAsync(12_000);
    await assertion;
  });
});
