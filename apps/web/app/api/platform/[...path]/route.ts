import type { NextRequest } from "next/server";

export const dynamic = "force-dynamic";

const allowedMethods = new Set(["GET", "POST"]);

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  if (!allowedMethods.has(request.method)) {
    return Response.json({ error: { code: "method_not_allowed", message: "Method is unavailable." } }, { status: 405 });
  }
  const workspaceKey = request.headers.get("x-workspace-key")?.trim();
  if (!workspaceKey) {
    return Response.json(
      { error: { code: "invalid_credentials", message: "Workspace access key is required." } },
      { status: 401 },
    );
  }
  const baseUrl = process.env.CONTROL_PLANE_URL?.trim() || "http://127.0.0.1:3001";
  const { path } = await context.params;
  const target = new URL(`/v1/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`, baseUrl);
  const contentType = request.headers.get("content-type");
  const headers = new Headers({ authorization: `Bearer ${workspaceKey}` });
  if (contentType) headers.set("content-type", contentType);
  try {
    const upstream = await fetch(target, {
      method: request.method,
      headers,
      ...(request.method === "GET" ? {} : { body: await request.arrayBuffer() }),
      cache: "no-store",
      signal: AbortSignal.timeout(125_000),
    });
    const responseHeaders = new Headers();
    for (const name of ["content-type", "content-disposition", "www-authenticate"]) {
      const value = upstream.headers.get(name);
      if (value) responseHeaders.set(name, value);
    }
    return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
  } catch {
    return Response.json(
      { error: { code: "service_unavailable", message: "The knowledge service is unavailable." } },
      { status: 503 },
    );
  }
}

export const GET = proxy;
export const POST = proxy;
