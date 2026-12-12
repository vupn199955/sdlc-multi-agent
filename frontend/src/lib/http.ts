export function apiEndpoint(path: string): URL {
  const base = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (!base) {
    throw new Error("Set NEXT_PUBLIC_API_BASE_URL to the FastAPI base URL.");
  }

  const invalidBase =
    "NEXT_PUBLIC_API_BASE_URL must be a valid HTTP(S) base URL.";
  let url: URL;
  try {
    url = new URL(base);
  } catch {
    throw new Error(invalidBase);
  }

  if (
    (url.protocol !== "http:" && url.protocol !== "https:") ||
    url.username ||
    url.password ||
    url.search ||
    url.hash
  ) {
    throw new Error(invalidBase);
  }

  url.pathname = `${url.pathname.replace(/\/+$/, "")}${path}`;
  return url;
}
export async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const endpoint = apiEndpoint(path);
  const response = await fetch(endpoint, {
    cache: "no-store",
    ...options,
  }).catch((error: unknown) => {
    if (options.signal?.aborted) throw error;
    throw new Error(
      "Could not reach FastAPI. Check that the backend is running.",
    );
  });
  const result = await response.json().catch(() => null);
  if (!response.ok || result === null) {
    throw new Error(
      typeof result?.detail === "string"
        ? result.detail
        : response.status === 422
          ? "The request contains invalid data."
          : "The backend could not complete this request. Try again.",
    );
  }
  return result;
}
