import { connection } from "next/server";
import { listJobs } from "@/mock/store";
import { refreshApiJobs } from "@/local/api-bridge";

export async function GET() {
  await connection(); // per-request: job status depends on the current time
  await refreshApiJobs();
  return Response.json(listJobs(Date.now()));
}
