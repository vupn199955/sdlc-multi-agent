type Project = {
  id: number;
  owner: string;
  name: string;
  ssh_url: string;
  created_at: string;
};

function projectsEndpoint(): URL {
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

  url.pathname = `${url.pathname.replace(/\/+$/, "")}/projects`;
  return url;
}

export async function createProject(sshUrl: string): Promise<Project> {
  const endpoint = projectsEndpoint();
  const timeout = AbortSignal.timeout(135_000);
  const timeoutMessage = "The onboarding request timed out. Try again.";
  const response = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ssh_url: sshUrl.trim() }),
    signal: timeout,
  }).catch(() => {
    throw new Error(
      timeout.aborted
        ? timeoutMessage
        : "Could not reach the onboarding service. Try again.",
    );
  });

  const result: (Project & { detail?: unknown }) | null = await response
    .json()
    .catch(() => null);
  if (timeout.aborted) {
    throw new Error(timeoutMessage);
  }

  if (!response.ok) {
    throw new Error(
      typeof result?.detail === "string"
        ? result.detail
        : response.status === 422
          ? "Enter a GitHub SSH URL to continue."
          : "The onboarding service could not complete the request. Try again.",
    );
  }

  if (typeof result?.owner !== "string" || typeof result.name !== "string") {
    throw new Error("The onboarding service returned an unexpected response.");
  }

  return result;
}
