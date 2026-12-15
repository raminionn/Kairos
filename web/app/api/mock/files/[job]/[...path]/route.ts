import { createReadStream } from "node:fs";
import { readFile } from "node:fs/promises";
import { Readable } from "node:stream";
import { join } from "node:path";
import type { NextRequest } from "next/server";
import { resolveMockFile } from "@/mock/media";
import { byteRange } from "@/local/local";
import { readLocalFile } from "@/local/runner";
import { apiFile } from "@/local/api-bridge";

let cover: string | undefined;
async function coverDataUri() {
  cover ??= `data:image/jpeg;base64,${(await readFile(join(process.cwd(), "public/mock/slides/cover.jpg"))).toString("base64")}`;
  return cover;
}

/** Photos redirect to public/mock; slides are SVG; videos and PDFs do not exist in the mock. */
export async function GET(req: NextRequest, ctx: RouteContext<"/api/mock/files/[job]/[...path]">) {
  const { job, path: parts } = await ctx.params;
  const path = parts.join("/");
  const bridged = await apiFile(job, path, req);
  if (bridged instanceof Response) return bridged;
  const real = bridged ?? readLocalFile(job, path);
  if (real) {
    // Stream only the bytes asked for, so the player can seek in large videos without reading the whole file.
    const range = byteRange(req.headers.get("range"), real.size);
    const head = { "content-type": real.type, "accept-ranges": "bytes", "cache-control": "no-store" };
    if (range === "invalid") return new Response(null, { status: 416, headers: { ...head, "content-range": `bytes */${real.size}` } });
    const { start, end } = range ?? { start: 0, end: real.size - 1 };
    const body = Readable.toWeb(createReadStream(real.path, { start, end })) as ReadableStream;
    return new Response(body, range
      ? { status: 206, headers: { ...head, "content-range": `bytes ${start}-${end}/${real.size}`, "content-length": String(end - start + 1) } }
      : { headers: { ...head, "content-length": String(real.size) } });
  }
  const file = resolveMockFile(path, path === "slides/1.png" ? await coverDataUri() : undefined);
  if (!file) return Response.json({ detail: "The mock API has no such file." }, { status: 404 });
  if ("redirect" in file) return Response.redirect(new URL(file.redirect, req.url), 307);
  return new Response(file.svg, { headers: { "content-type": "image/svg+xml", "cache-control": "no-store" } });
}
