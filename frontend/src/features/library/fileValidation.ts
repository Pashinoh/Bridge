/**
 * Client-side pre-check for audio file uploads.
 *
 * These are fast pre-checks only. The server remains the authority on accepted
 * types and sizes; a rejected file here is never uploaded.
 */
export const MAX_UPLOAD_MB = 50;
export const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024;

const ACCEPTED_EXTENSIONS = new Set([
  "mp3",
  "wav",
  "flac",
  "ogg",
  "m4a",
  "aac",
  "webm",
  "opus",
]);

export function getFileExtension(file: File): string {
  return file.name.split(".").pop()?.toLowerCase() ?? "";
}

export function validateFile(file: File): { ok: true } | { ok: false; reason: "type" | "size" } {
  const ext = getFileExtension(file);
  if (!ACCEPTED_EXTENSIONS.has(ext)) {
    return { ok: false, reason: "type" };
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    return { ok: false, reason: "size" };
  }
  return { ok: true };
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${Math.round(kb)} KB`;
  const mb = kb / 1024;
  return `${Math.round(mb * 10) / 10} MB`;
}
