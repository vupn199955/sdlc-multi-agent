const projectsEndpoint = "http://127.0.0.1:8000/projects";

export async function POST(request: Request) {
  const contentType = request.headers.get("content-type")?.split(";")[0];
  if (contentType?.trim().toLowerCase() !== "application/json") {
    return Response.json(
      { detail: "Send the GitHub SSH URL as JSON." },
      { status: 422 },
    );
  }

  const timeout = AbortSignal.timeout(135_000);
  try {
    const response = await fetch(projectsEndpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: await request.text(),
      signal: timeout,
    });
    return new Response(response.body, {
      status: response.status,
      headers: {
        "Content-Type": response.headers.get("content-type") ?? "text/plain",
      },
    });
  } catch {
    return Response.json(
      {
        detail: timeout.aborted
          ? "The onboarding request timed out. Try again."
          : "Could not reach the onboarding service. Check that the backend is running.",
      },
      { status: timeout.aborted ? 504 : 502 },
    );
  }
}
