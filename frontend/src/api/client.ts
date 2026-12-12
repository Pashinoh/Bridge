export const API_BASE_URL = (import.meta.env?.VITE_API_BASE_URL || "/api/v1").replace(
  /\/+$/,
  "",
);

/**
 * Options for apiFetch requests.
 */
export interface ApiFetchOptions extends RequestInit {
  /** For file uploads - called with (loaded, total) bytes transferred */
  onUploadProgress?: (loaded: number, total: number) => void;
  /** Retry attempts for idempotent GET/HEAD requests on failure */
  retry?: number;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/** Resolve a request path against the API base without dropping or duplicating the base path. */
export function resolveApiUrl(pathOrUrl: string): string {
  if (
    /^https?:\/\//i.test(pathOrUrl) ||
    pathOrUrl.startsWith("blob:") ||
    pathOrUrl.startsWith("data:")
  ) {
    return pathOrUrl;
  }
  const base = API_BASE_URL;
  const basePath = /^https?:\/\//i.test(base)
    ? new URL(base).pathname.replace(/\/+$/, "")
    : base;
  const path = pathOrUrl.startsWith("/") ? pathOrUrl : `/${pathOrUrl}`;
  const suffix =
    basePath && (path === basePath || path.startsWith(`${basePath}/`))
      ? path.slice(basePath.length) || "/"
      : path;
  return `${base}${suffix}`;
}

const DEFAULT_RETRY = 0;

/** Check if request method is idempotent (safe to retry automatically). */
function isIdempotent(method: string | undefined): boolean {
  const m = (method || "GET").toUpperCase();
  return m === "GET" || m === "HEAD" || m === "OPTIONS";
}

/** Check if error status is a 4xx client error (don't auto-retry). */
function isClientError(status: number): boolean {
  return status >= 400 && status < 500;
}

export async function apiFetch<T = unknown>(
  path: string,
  options: ApiFetchOptions = {},
): Promise<T> {
  const {
    onUploadProgress,
    retry = DEFAULT_RETRY,
    ...fetchOptions
  } = options;

  const headers = new Headers(fetchOptions.headers);
  const body = fetchOptions.body;
  if (!(body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const url = resolveApiUrl(path);

  // Use XMLHttpRequest for upload progress support when needed
  if (onUploadProgress && body instanceof FormData) {
    return new Promise<T>((resolve, reject) => {
      const xhr = new XMLHttpRequest();

      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) {
          onUploadProgress(event.loaded, event.total);
        }
      };

      xhr.open(fetchOptions.method || "GET", url);
      headers.forEach((value, key) => {
        xhr.setRequestHeader(key, value);
      });

      xhr.onload = () => {
        if (xhr.status >= 400) {
          const err = new ApiError(xhr.status, xhr.responseText || `HTTP ${xhr.status}`);
          reject(err);
        } else {
          try {
            if (xhr.status === 204) {
              resolve(undefined as T);
            } else {
              resolve(JSON.parse(xhr.responseText) as T);
            }
          } catch (parseErr) {
            reject(new ApiError(xhr.status, `Parse error: ${parseErr}`));
          }
        }
      };

      xhr.onerror = () => {
        reject(new ApiError(0, "Network error"));
      };

      xhr.send(body);
    });
  }

  // Standard fetch for JSON requests or FormData without progress callback
  let attempt = 0;
  const shouldRetry = (method: string | undefined, status: number) =>
    isIdempotent(method) && !isClientError(status) && attempt < retry;

  while (true) {
    const response = await fetch(url, {
      ...fetchOptions,
      headers,
    });

    if (!response.ok) {
      if (shouldRetry(fetchOptions.method, response.status)) {
        attempt += 1;
        continue;
      }
      const text = await response.text().catch(() => response.statusText);
      throw new ApiError(response.status, text || `HTTP ${response.status}`);
    }

    if (response.status === 204) {
      return undefined as T;
    }

    return (await response.json()) as T;
  }
}
