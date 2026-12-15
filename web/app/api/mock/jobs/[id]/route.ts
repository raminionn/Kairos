import { connection, type NextRequest } from "next/server";
import type { JobKind } from "@/lib/api-types";
import { createJob, getJob } from "@/mock/store";
import { validateCreate } from "@/mock/validate";
import { LOCAL, startLocalJob } from "@/local/runner";
import { API_URL, refreshApiJobs, startApiVideoJob } from "@/local/api-bridge";

const KINDS: JobKind[] = ["video", "product", "carousel"];

/** GET /jobs/{id} */
export async function GET(_req: NextRequest, ctx: RouteContext<"/api/mock/jobs/[id]">) {
  await connection();
  await refreshApiJobs();
  const job = getJob((await ctx.params).id, Date.now());
  return job ? Response.json(job) : Response.json({ detail: "Job not found." }, { status: 404 });
}

/** POST /jobs/{kind}: here the segment is the job kind, as in the real API. */
export async function POST(req: NextRequest, ctx: RouteContext<"/api/mock/jobs/[id]">) {
  const kind = (await ctx.params).id as JobKind;
  if (!KINDS.includes(kind)) return Response.json({ detail: "Unknown job kind." }, { status: 404 });
  const form = await req.formData().catch(() => null);
  if (!form) return Response.json({ detail: "Send the job as multipart form data." }, { status: 400 });
  const result = validateCreate(kind, form);
  if (!result.ok) return Response.json({ detail: result.error }, { status: 422 });
  if (LOCAL || (API_URL && kind === "video")) {
    // KAIROS_API_URL: video runs on the FastAPI app in api/. KAIROS_LOCAL=1: the CLIs run from here.
    const started = API_URL && kind === "video" ? await startApiVideoJob(form, result.input) : await startLocalJob(kind, form, result.input);
    return "problem" in started ? Response.json({ detail: started.problem }, { status: started.code }) : Response.json(started, { status: 201 });
  }
  return Response.json(createJob(kind, result.input), { status: 201 });
}
