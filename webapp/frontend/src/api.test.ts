import { describe, it, expect, vi, afterEach } from "vitest";
import { api, runStage } from "./api";
import type { RunEvent } from "./types";

function mockResponse(opts: {
  ok: boolean;
  status: number;
  statusText: string;
  json: () => Promise<unknown>;
}): Response {
  return opts as unknown as Response;
}

describe("api error handling (j<T>)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("throws '{status}: {detail}' when the response body has a JSON detail field", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        mockResponse({
          ok: false,
          status: 500,
          statusText: "Internal Server Error",
          json: () => Promise.resolve({ detail: "boom" }),
        }),
      ),
    );
    await expect(api.health()).rejects.toThrow("500: boom");
  });

  it("falls back to statusText when the error body isn't valid JSON", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        mockResponse({
          ok: false,
          status: 404,
          statusText: "Not Found",
          json: () => Promise.reject(new Error("invalid json")),
        }),
      ),
    );
    await expect(api.health()).rejects.toThrow("404: Not Found");
  });
});

describe("api.diff query string", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function stubOkFetch() {
    const fetchMock = vi.fn().mockResolvedValue(
      mockResponse({
        ok: true,
        status: 200,
        statusText: "OK",
        json: () =>
          Promise.resolve({
            job_id: "job-1",
            kind: "cv",
            from_rev: null,
            to_rev: null,
            ops: [],
            added: 0,
            removed: 0,
            rewritten: 0,
          }),
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  }

  it("omits from_rev/to_rev when falsy", async () => {
    const fetchMock = stubOkFetch();
    await api.diff("job-1", "cv");
    const url = fetchMock.mock.calls[0][0] as string;
    expect(url).toContain("kind=cv");
    expect(url).not.toContain("from_rev");
    expect(url).not.toContain("to_rev");
  });

  it("includes from_rev/to_rev when set", async () => {
    const fetchMock = stubOkFetch();
    await api.diff("job-1", "cv", 3, 5);
    const url = fetchMock.mock.calls[0][0] as string;
    expect(url).toContain("from_rev=3");
    expect(url).toContain("to_rev=5");
  });
});

describe("runStage (SSE)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function streamFromChunks(chunks: string[]): ReadableStream<Uint8Array> {
    const encoder = new TextEncoder();
    let i = 0;
    return new ReadableStream<Uint8Array>({
      pull(controller) {
        if (i < chunks.length) {
          controller.enqueue(encoder.encode(chunks[i]));
          i += 1;
        } else {
          controller.close();
        }
      },
    });
  }

  function frame(e: RunEvent): string {
    return `event: agent-step\ndata: ${JSON.stringify(e)}\n\n`;
  }

  it("fires onEvent once per SSE frame, including a frame split across two chunks", async () => {
    const e1: RunEvent = { step: 1, agent: "job-analyst", status: "done", message: "m1" };
    const e2: RunEvent = { step: 2, agent: "cv-tailor", status: "running", message: "m2" };
    const e3: RunEvent = { step: 3, agent: "cv-tailor", status: "done", message: "m3" };
    const f1 = frame(e1);
    const f2 = frame(e2); // this frame's bytes will straddle the chunk boundary below
    const f3 = frame(e3);
    const combined = f1 + f2 + f3;
    const splitAt = f1.length + Math.floor(f2.length / 2);

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: streamFromChunks([combined.slice(0, splitAt), combined.slice(splitAt)]),
    } as unknown as Response);
    vi.stubGlobal("fetch", fetchMock);

    const events: RunEvent[] = [];
    const stop = runStage("job-1", "full", (e) => events.push(e));
    await vi.waitFor(() => expect(events.length).toBe(3));
    expect(events).toEqual([e1, e2, e3]);
    stop();
  });

  it("flushes the trailing buffer when the final SSE frame has no closing blank line", async () => {
    const e1: RunEvent = { step: 1, agent: "job-analyst", status: "done", message: "m1" };
    const e2: RunEvent = { step: 2, agent: "cv-tailor", status: "done", message: "m2" };
    // The stream closes right after the last frame's data line — no trailing "\n\n" — so the last
    // event only surfaces if the post-loop buffer flush (api.ts) fires.
    const combined = frame(e1) + `event: agent-step\ndata: ${JSON.stringify(e2)}\n`;

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: streamFromChunks([combined]),
    } as unknown as Response);
    vi.stubGlobal("fetch", fetchMock);

    const events: RunEvent[] = [];
    const stop = runStage("job-1", "full", (e) => events.push(e));
    await vi.waitFor(() => expect(events.length).toBe(2));
    expect(events).toEqual([e1, e2]);
    stop();
  });

  it("does not throw on a non-OK response; emits a failed-shaped event instead", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 500,
      statusText: "Internal Server Error",
      json: () => Promise.resolve({ detail: "boom" }),
    } as unknown as Response);
    vi.stubGlobal("fetch", fetchMock);

    const events: RunEvent[] = [];
    expect(() => runStage("job-1", "full", (e) => events.push(e))).not.toThrow();
    await vi.waitFor(() => expect(events.length).toBe(1));
    expect(events[0].status).toBe("failed");
    expect(events[0].message).toContain("500");
    expect(events[0].message).toContain("boom");
  });
});
