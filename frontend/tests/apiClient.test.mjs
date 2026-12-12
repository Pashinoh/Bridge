import assert from "node:assert/strict";
import test from "node:test";
import { apiFetch, ApiError } from "../src/api/client.ts";

const originalFetch = globalThis.fetch;

function stubFetch(handler) {
  const calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    return handler(url, init, calls.length);
  };
  return calls;
}

function restoreFetch() {
  globalThis.fetch = originalFetch;
}

test("JSON request sends method, body, content type and parses the response", async () => {
  const calls = stubFetch(async () => ({
    ok: true,
    status: 200,
    json: async () => ({ id: "track-1" }),
  }));
  try {
    const result = await apiFetch("/library/tracks", {
      method: "POST",
      body: JSON.stringify({ name: "Mix" }),
    });
    assert.deepEqual(result, { id: "track-1" });
    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "/api/v1/library/tracks");
    assert.equal(calls[0].init.method, "POST");
    assert.equal(calls[0].init.body, JSON.stringify({ name: "Mix" }));
    assert.equal(calls[0].init.headers.get("Content-Type"), "application/json");
  } finally {
    restoreFetch();
  }
});

test("multipart upload keeps the browser boundary and reports progress", async () => {
  const form = new FormData();
  form.append("file", new Blob(["audio"], { type: "audio/wav" }), "take.wav");

  const originalXhr = globalThis.XMLHttpRequest;
  const sentHeaders = [];
  let sentBody = null;
  class FakeXhr {
    constructor() {
      this.upload = {};
      this.status = 200;
      this.responseText = '{"id":"track-2"}';
    }
    open(method, url) {
      this.method = method;
      this.url = url;
    }
    setRequestHeader(key, value) {
      sentHeaders.push([key, value]);
    }
    send(body) {
      sentBody = body;
      this.upload.onprogress?.({ lengthComputable: true, loaded: 50, total: 100 });
      this.onload?.();
    }
  }
  globalThis.XMLHttpRequest = FakeXhr;
  const progress = [];
  try {
    const result = await apiFetch("/assets/upload", {
      method: "POST",
      body: form,
      onUploadProgress: (loaded, total) => progress.push([loaded, total]),
    });
    assert.deepEqual(result, { id: "track-2" });
    assert.deepEqual(progress, [[50, 100]]);
    assert.equal(sentBody, form);
    assert.ok(
      !sentHeaders.some(([key]) => key.toLowerCase() === "content-type"),
      "multipart upload must not set Content-Type so the browser can add the boundary",
    );
  } finally {
    globalThis.XMLHttpRequest = originalXhr;
    restoreFetch();
  }
});

test("failed request raises ApiError with status and server message", async () => {
  stubFetch(async () => ({
    ok: false,
    status: 422,
    statusText: "Unprocessable Entity",
    text: async () => "Unsupported audio type",
  }));
  try {
    await assert.rejects(
      () => apiFetch("/assets/upload", { method: "POST", body: "{}" }),
      (error) => {
        assert.ok(error instanceof ApiError);
        assert.equal(error.status, 422);
        assert.equal(error.message, "Unsupported audio type");
        return true;
      },
    );
  } finally {
    restoreFetch();
  }
});

test("retries are bounded and never applied to mutations or client errors", async () => {
  const mutationCalls = stubFetch(async () => ({
    ok: false,
    status: 500,
    statusText: "Server Error",
    text: async () => "boom",
  }));
  try {
    await assert.rejects(() =>
      apiFetch("/library/tracks", { method: "POST", body: "{}", retry: 2 }),
    );
    assert.equal(mutationCalls.length, 1, "non-idempotent requests must not be retried");
  } finally {
    restoreFetch();
  }

  const clientErrorCalls = stubFetch(async () => ({
    ok: false,
    status: 404,
    statusText: "Not Found",
    text: async () => "missing",
  }));
  try {
    await assert.rejects(() => apiFetch("/library/tracks", { retry: 2 }));
    assert.equal(clientErrorCalls.length, 1, "4xx responses must not be retried");
  } finally {
    restoreFetch();
  }

  const serverErrorCalls = stubFetch(async () => ({
    ok: false,
    status: 500,
    statusText: "Server Error",
    text: async () => "boom",
  }));
  try {
    await assert.rejects(() => apiFetch("/library/tracks", { retry: 2 }));
    assert.equal(serverErrorCalls.length, 3, "idempotent 5xx failures retry up to the bound");
  } finally {
    restoreFetch();
  }
});
