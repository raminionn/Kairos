import { readFile } from "node:fs/promises";
import { join } from "node:path";
import type { NextRequest } from "next/server";
import { resolveMockFile } from "@/mock/media";
import { readLocalFile } from "@/local/runner";

let cover: string | undefined;
async function coverDataUri() {
  cover ??= `data:image/jpeg;base64,${(await readFile(join(process.cwd(), "public/mock/slides/cover.jpg"))).toString("base64")}`;
  return cover;
}

/** Photos redirect to public/mock; slides are SVG; videos and PDFs do not exist in the mock. */
export async function GET(req: NextRequest, ctx: RouteContext<"/api/mock/files/[job]/[...path]">) {
  const { job, path: parts } = await ctx.params;
  const path = parts.join("/");
  const real = readLocalFile(job, path);
  if (real) {
    // Range lets the browser seek in local test videos.
    const m = /bytes=(\d+)-(\d*)/.exec(req.headers.get("range") ?? "");
    if (!m) return new Response(new Uint8Array(real.body), { headers: { "content-type": real.type, "cache-control": "no-store", "accept-ranges": "bytes" } });
    const size = real.body.length, start = Number(m[1]), end = m[2] ? Math.min(Number(m[2]), size - 1) : size - 1;
    return new Response(new Uint8Array(real.body.subarray(start, end + 1)), { status: 206, headers: {
      "content-type": real.type, "accept-ranges": "bytes", "content-range": `bytes ${start}-${end}/${size}`, "cache-control": "no-store" } });
  }
  const file = resolveMockFile(path, path === "slides/1.png" ? await coverDataUri() : undefined);
  if (!file) return Response.json({ detail: "The mock API has no such file." }, { status: 404 });
  if ("redirect" in file) return Response.redirect(new URL(file.redirect, req.url), 307);
  return new Response(file.svg, { headers: { "content-type": "image/svg+xml", "cache-control": "no-store" } });
}
