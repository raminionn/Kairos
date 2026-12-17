import type { Category, JobKind } from "@/lib/api-types";
import { CAPTION_STYLES, DEFAULT_CAPTION_STYLE, DEFAULT_HOOK_STYLE, HOOK_STYLES } from "@/lib/video-styles";

const VIDEO_EXT = ["mp4", "mov", "mkv", "webm"];
const IMAGE_EXT = ["jpg", "jpeg", "png", "webp"];
/** Extra photos per template: fashion = back view, mobile/web = other screens (contracts/product.py). */
export const EXTRA_MAX: Record<Category, number> = { food: 0, beauty: 0, fashion: 1, mobile: 4, web: 4 };
/** Images per job: one per prompt in product/templates/<category>.yaml. */
export const SHOTS: Record<Category, number> = { food: 2, beauty: 2, fashion: 3, mobile: 3, web: 3 };
const CATEGORIES = Object.keys(EXTRA_MAX) as Category[];
// kairos_carousel values and limits (carousel/kairos_carousel/brief.py, render.py THEMES).
export const GOALS = ["launch", "tips", "offer", "educate"];
/** Each theme brings its own brand colour (the form has no colour picker). */
export const THEME_COLORS: Record<string, string> = { editorial: "#5b12f5", midnight: "#5b12f5", notebook: "#3b4cca", bold: "#ff5a1f" };
export const THEMES = Object.keys(THEME_COLORS);
export const HEADING_MAX = 80;
export const DETAIL_MAX = 220;
const IMAGE_MAX = 4 * 1024 ** 2;
/** Optional carousel text fields, passed through as typed. */
const OPTIONAL = ["hook", "problem", "person", "site", "cta_heading", "cta_button", "tape"];
export const COVER_IMAGES_MAX = 3;

type Result = { ok: true; input: Record<string, unknown> } | { ok: false; error: string };

const fileName = (v: FormDataEntryValue | null) => (v && typeof v === "object" && "name" in v ? v.name : null);
const ext = (name: string) => name.split(".").pop()?.toLowerCase() ?? "";
const text = (form: FormData, key: string) => String(form.get(key) ?? "").trim();

/** Filled key point rows of the carousel form (empty rows skipped), with each row's optional image. */
export function pointRows(form: FormData) {
  const details = form.getAll("point_detail");
  const images = form.getAll("point_image");
  return form.getAll("point_heading").map((h, i) => {
    const img = images[i];
    return { row: i + 1, heading: String(h).trim(), detail: String(details[i] ?? "").trim(),
      image: img && typeof img !== "string" && img.size > 0 ? img : null };
  }).filter((r) => r.heading || r.detail);
}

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
    const hook_style = text(form, "hook_style") || DEFAULT_HOOK_STYLE;
    const caption_style = text(form, "caption_style") || DEFAULT_CAPTION_STYLE;
    if (!HOOK_STYLES.some((s) => s.value === hook_style)) return { ok: false, error: "Pick a hook style." };
    if (!CAPTION_STYLES.some((s) => s.value === caption_style)) return { ok: false, error: "Pick a caption style." };
    return { ok: true, input: { name, hook_style, caption_style } };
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
    return { ok: true, input: { name, category, ...(props && { props }), n_variants: SHOTS[category] } };
  }

  // Carousel: the fields kairos_carousel's brief needs (carousel/README.md). Python checks the other
  // text limits again and its message reaches the user, so only the common mistakes are caught here.
  const topic = text(form, "topic");
  if (!topic) return { ok: false, error: "Add a topic." };
  const username = text(form, "username").replace(/^@/, "");
  if (!username) return { ok: false, error: "Add your username." };
  if (!/^[\w.-]{1,39}$/.test(username)) return { ok: false, error: "Username: use letters, numbers, dots, dashes or underscores." };
  const points: { heading: string; detail?: string }[] = [];
  for (const { row, heading, detail } of pointRows(form)) {
    if (!heading) return { ok: false, error: `Key point ${row}: add a heading.` };
    if (heading.length > HEADING_MAX) return { ok: false, error: `Key point ${row}: keep the heading under ${HEADING_MAX} characters.` };
    if (detail.length > DETAIL_MAX) return { ok: false, error: `Key point ${row}: keep the detail under ${DETAIL_MAX} characters.` };
    points.push(detail ? { heading, detail } : { heading });
  }
  if (points.length < 1 || points.length > 5) return { ok: false, error: "Add 1 to 5 key points." };
  const goal = GOALS.includes(text(form, "goal")) ? text(form, "goal") : "tips";
  const theme = THEMES.includes(text(form, "theme")) ? text(form, "theme") : "editorial";
  const primary = THEME_COLORS[theme];
  const covers = form.getAll("cover_image").filter((f) => typeof f !== "string" && f.size > 0);
  if (covers.length > COVER_IMAGES_MAX) return { ok: false, error: `Add up to ${COVER_IMAGES_MAX} cover photos.` };
  for (const key of ["photo", "point_image", "cover_image"]) {
    for (const f of form.getAll(key)) {
      if (typeof f === "string" || f.size === 0) continue;
      if (!IMAGE_EXT.includes(ext(f.name))) return { ok: false, error: `${f.name}: use a jpg, png or webp image.` };
      if (f.size > IMAGE_MAX) return { ok: false, error: `${f.name}: images must be 4 MB or smaller.` };
    }
  }
  const labels = form.getAll("stat_label").map((v) => String(v).trim());
  const stats = form.getAll("stat_value").map((v, i) => ({ value: String(v).trim(), label: labels[i] ?? "" }))
    .filter((s) => s.value || s.label);
  if (stats.length === 1) return { ok: false, error: "Numbers: give at least 2 values, or none." };
  if (stats.some((s) => !s.value || !Number.isFinite(Number(s.value)))) return { ok: false, error: "Each number needs a numeric value, e.g. 40." };
  const optional = Object.fromEntries(OPTIONAL.map((k) => [k, text(form, k)]).filter(([, v]) => v));
  return { ok: true, input: { name: topic, topic, brand_name: username, handle: `@${username}`, primary, goal, theme, points, ...(stats.length && { stats }),
    ...(form.get("overview") && { overview: true }), ...(form.get("illustrate") && { illustrate: true }), ...optional } };
}
