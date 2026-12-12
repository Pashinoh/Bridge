import assert from "node:assert/strict";
import test from "node:test";
import {
  validateFile,
  getFileExtension,
  formatFileSize,
  MAX_UPLOAD_BYTES,
} from "../src/features/library/fileValidation.ts";

function file(name, size, type) {
  return new File([new ArrayBuffer(size)], name, { type });
}

test("getFileExtension returns lowercase extension", () => {
  assert.equal(getFileExtension(file("Song.MP3", 1000, "audio/mpeg")), "mp3");
  assert.equal(getFileExtension(file("song.wav", 1000, "audio/wav")), "wav");
  assert.equal(getFileExtension(file("noextension", 1000, "")), "noextension");
});

test("validateFile accepts allowed audio types under 50 MB", () => {
  for (const ext of ["mp3", "wav", "flac", "ogg", "m4a", "aac", "webm", "opus"]) {
    assert.deepEqual(validateFile(file(`track.${ext}`, 1024, "audio/mpeg")), {
      ok: true,
    });
  }
});

test("validateFile rejects disallowed types", () => {
  assert.deepEqual(validateFile(file("track.txt", 1000, "text/plain")), {
    ok: false,
    reason: "type",
  });
  assert.deepEqual(validateFile(file("track.jpg", 1000, "image/jpeg")), {
    ok: false,
    reason: "type",
  });
});

test("validateFile rejects files over 50 MB", () => {
  const over = file("big.mp3", MAX_UPLOAD_BYTES + 1, "audio/mpeg");
  assert.deepEqual(validateFile(over), { ok: false, reason: "size" });

  const atLimit = file("limit.mp3", MAX_UPLOAD_BYTES, "audio/mpeg");
  assert.deepEqual(validateFile(atLimit), { ok: true });
});

test("formatFileSize converts bytes", () => {
  assert.equal(formatFileSize(0), "0 B");
  assert.equal(formatFileSize(500), "500 B");
  assert.equal(formatFileSize(1500), "1 KB");
  assert.equal(formatFileSize(1024 * 1024 * 50), "50 MB");
});
