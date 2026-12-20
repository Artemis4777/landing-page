const id = "[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}";
const item = new RegExp("^/api/author/posts/" + id + "(/publish|/unpublish)?$");
const version = new RegExp("^\\?version=(" + id + "|legacy)$");

type Dependencies = {
  origin: string;
  verify(token: string): Promise<unknown>;
  invoke(event: object): Promise<{ statusCode: number; body: string; isBase64Encoded?: boolean }>;
};

function reply(status: number, body: string | null = null) {
  return new Response(body, { status, headers: {
    "Content-Type": "application/json", "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
  } });
}

export async function editor(request: Request, deps: Dependencies) {
  const { method, headers } = request;
  const { pathname, search } = new URL(request.url);
  const match = item.exec(pathname);
  const allowed = match
    ? version.test(search) && (match[1] ? method === "POST" : ["PUT", "DELETE"].includes(method))
    : !search && ((pathname === "/api/author/posts" && ["GET", "POST"].includes(method))
      || (pathname === "/api/author/posts/release" && method === "GET"));
  if (!allowed) return reply(404);
  if (!/^https:\/\/[a-z0-9.-]+$/.test(deps.origin)) return reply(503);
  if (headers.get("sec-fetch-site") !== "same-origin" ||
      (method !== "GET" && headers.get("origin") !== deps.origin)) return reply(403);

  const token = /^Bearer ([\w.-]{1,16384})$/.exec(headers.get("authorization") ?? "")?.[1];
  if (!token) return reply(401);
  try {
    await deps.verify(token);
  } catch {
    return reply(401);
  }
  let body = "";
  if (method === "POST" || method === "PUT") {
    if (headers.get("content-type") !== "application/json") return reply(415);
    try {
      body = await request.text();
      if (Buffer.byteLength(body) > 1900000) return reply(413);
      JSON.parse(body);
    } catch {
      return reply(400);
    }
  }
  try {
    const result = await deps.invoke({
      version: "2.0", rawPath: pathname, rawQueryString: search.slice(1),
      requestContext: { http: { method, path: pathname, sourceIp: "0.0.0.0" } },
      headers: { authorization: "Bearer " + token, "content-type": "application/json" },
      body, isBase64Encoded: false,
    });
    if (result.statusCode === 204) return reply(204);
    if ([400, 401, 403, 404, 409, 422].includes(result.statusCode)) return reply(result.statusCode);
    if (![200, 201].includes(result.statusCode) || result.isBase64Encoded) return reply(502);
    return reply(result.statusCode, JSON.stringify(JSON.parse(result.body)));
  } catch {
    return reply(502);
  }
}
