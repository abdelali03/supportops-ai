type Context = { params: Promise<{ path: string[] }> };

async function proxy(request: Request, context: Context) {
  const { path } = await context.params;
  const endpoint = path.join("/");
  const allowed = request.method === "GET"
    ? /^(ready|workflow\/[0-9a-f-]{36}(\/trace)?)$/i.test(endpoint)
    : /^(workflow\/run|workflow\/approve)$/.test(endpoint);
  if (!allowed) return Response.json({ detail: "Not found" }, { status: 404 });

  if (request.method === "POST") {
    const origin = request.headers.get("origin");
    if (request.headers.get("sec-fetch-site") === "cross-site" ||
        (origin && new URL(origin).host !== request.headers.get("host"))) {
      return Response.json({ detail: "Forbidden" }, { status: 403 });
    }
    if (!request.headers.get("content-type")?.startsWith("application/json")) {
      return Response.json({ detail: "JSON required" }, { status: 415 });
    }
  }

  // Server environment only: the browser never receives the deployment token.
  let token: unknown;
  try {
    token = Object.values(JSON.parse(process.env.API_TOKENS || "{}"))[0];
  } catch { /* Invalid configuration is reported without exposing secrets. */ }
  if (typeof token !== "string" || token.length < 32) {
    return Response.json({ detail: "Serverzugriff ist nicht konfiguriert." }, { status: 503 });
  }

  try {
    const backend = process.env.BACKEND_URL || "http://127.0.0.1:8000";
    const response = await fetch(`${backend}/${endpoint}${new URL(request.url).search}`, {
      method: request.method,
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: request.method === "POST" ? await request.text() : undefined,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(240000),
    });
    return new Response(response.body, {
      status: response.status,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  } catch {
    return Response.json({ detail: "Backend nicht erreichbar." }, { status: 502 });
  }
}

export { proxy as GET, proxy as POST };
