import type { Category, JobKind } from "@/lib/api-types";

const VIDEO_EXT = ["mp4", "mov", "mkv", "webm"];
const IMAGE_EXT = ["jpg", "jpeg", "png", "webp"];
/** Extra photos per template: fashion = back view, mobile/web = other screens (contracts/product.py). */
export const EXTRA_MAX: Record<Category, number> = { food: 0, beauty: 0, fashion: 1, mobile: 4, web: 4 };
const CATEGORIES = Object.keys(EXTRA_MAX) as Category[];

type Result = { ok: true; input: Record<string, unknown> } | { ok: false; error: string };

const fileName = (v: FormDataEntryValue | null) => (v && typeof v === "object" && "name" in v ? v.name : null);
const ext = (name: string) => name.split(".").pop()?.toLowerCase() ?? "";
const text = (form: FormData, key: string) => String(form.get(key) ?? "").trim();

/** Chosen extra photos: "back" for fashion, "extra" for mobile/web. Hidden fields of other templates are ignored. */
export function productExtras(form: FormData, category: Category): File[] {
  if (!EXTRA_MAX[category]) return [];
  return form.getAll(category === "fashion" ? "back" : "extra").filter((f): f is File => typeof f !== "string" && f.size > 0);
}

/** Same checks the real API makes on POST /jobs/<kind> (system design section 8). */
export function validateCreate(kind: JobKind, form: FormData): Result {
  if (kind === "video") {
    const name = fileName(form.get("file"));
    if (!name || !VIDEO_EXT.includes(ext(name))) return { ok: false, error: "Video must be mp4, mov, mkv or webm." };
    return { ok: true, input: { name } };
  }

  if (kind === "product") {
    const name = fileName(form.get("file"));
    if (!name || !IMAGE_EXT.includes(ext(name))) return { ok: false, error: "Image must be jpg, png or webp." };
    const category = text(form, "category") as Category;
    if (!CATEGORIES.includes(category)) return { ok: false, error: "Pick a template." };
    const extras = productExtras(form, category);
    if (extras.length > EXTRA_MAX[category]) {
      return { ok: false, error: category === "fashion" ? "Add only one back photo." : "Add up to 4 more screens." };
    }
    if (extras.some((f) => !IMAGE_EXT.includes(ext(f.name)))) return { ok: false, error: "Image must be jpg, png or webp." };
    const props = text(form, "props");
    // fashion without a back photo gives 2 images (front flat, close-up); everything else gives 3.
    const n_variants = category === "fashion" && extras.length === 0 ? 2 : 3;
    return { ok: true, input: { name, category, ...(props && { props }), n_variants } };
  }

  const topic = text(form, "topic");
  const body = text(form, "text");
  const source_job_id = text(form, "source_job_id");
  if (!topic && !body && !source_job_id) return { ok: false, error: "Add a topic, text or a source video." };
  return {
    ok: true,
    input: {
      name: topic || body.slice(0, 40) || "From video",
      ...(topic && { topic }),
      ...(body && { text: body }),
      ...(source_job_id && { source_job_id }),
    },
  };
}
