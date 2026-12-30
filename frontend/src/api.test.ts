import { afterEach, describe, expect, it, vi } from "vitest";

import { api, streamSse } from "./api";

function makeSseResponse(chunks: string[], status = 200): Response {
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });
  return new Response(stream, {
    status,
    headers: { "Content-Type": "text/event-stream" },
  });
}

describe("API client and SSE streaming", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("throws a helpful error when proxy returns non-JSON 200 HTML", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response("<!doctype html><html></html>", {
        status: 200,
        headers: { "Content-Type": "text/html" },
      }),
    );
    await expect(api("/vehicles")).rejects.toThrow(/non-JSON/i);
  });

  it("handles 204 No Content without parsing JSON", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(null, { status: 204 }),
    );
    await expect(api<void>("/auth/logout", { method: "POST" })).resolves.toBeUndefined();
  });

  it("parses split SSE frames across network chunks in order", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      makeSseResponse([
        'event: status\ndata: {"stage":"searching","message":"Searching"}\n\n',
        'event: delta\ndata: {"text":"Use 0W-"',
        '}\n\nevent: delta\ndata: {"text":"20 oil"}\n\n',
        'event: sources\ndata: {"sources":[{"source_id":"S1","title":"Manual","url":"https://example.com","source_type":"web","retrieved_at":""}],"documents_retrieved":1,"documents_indexed":0,"cached":false}\n\n',
        'event: done\ndata: {"answer":"Use 0W-20 oil"}\n\n',
      ]),
    );

    const stages: string[] = [];
    const deltas: string[] = [];
    let sourceCount = 0;
    let doneAnswer = "";

    await streamSse<{ answer: string }>(
      "/assistant/vehicles/1/ask/stream",
      { question: "oil?" },
      {
        onStatus: (ev) => stages.push(ev.stage),
        onDelta: (text) => deltas.push(text),
        onSources: (ev) => {
          sourceCount = ev.sources.length;
        },
        onDone: (payload) => {
          doneAnswer = payload.answer;
        },
      },
    );

    expect(stages).toEqual(["searching"]);
    expect(deltas.join("")).toBe("Use 0W-20 oil");
    expect(sourceCount).toBe(1);
    expect(doneAnswer).toBe("Use 0W-20 oil");
  });

  it("surfaces SSE error events as rejected promises", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      makeSseResponse([
        'event: error\ndata: {"detail":"Provider failed"}\n\n',
      ]),
    );
    const errors: string[] = [];
    await expect(
      streamSse(
        "/assistant/vehicles/1/ask/stream",
        { question: "fail?" },
        { onError: (msg) => errors.push(msg) },
      ),
    ).rejects.toThrow("Provider failed");
    expect(errors).toEqual(["Provider failed"]);
  });
});
