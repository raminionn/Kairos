import { describe, expect, it } from "vitest";
import { pointRows, productExtras, validateCreate } from "./validate";

const file = (name: string) => new File(["x"], name);
const form = (fields: Record<string, string | File>) => {
  const f = new FormData();
  for (const [k, v] of Object.entries(fields)) f.append(k, v);
  return f;
};

describe("validateCreate", () => {
  it("rejects a video with the wrong type", () => {
    expect(validateCreate("video", form({ file: file("a.txt") }))).toEqual({ ok: false, error: "Video must be mp4, mov, mkv or webm." });
  });

  it("accepts an upper-case video extension and keeps the name", () => {
    expect(validateCreate("video", form({ file: file("a.MP4") })))
      .toEqual({ ok: true, input: { name: "a.MP4", hook_style: "dark", caption_style: "yellow" } });
  });

  it("keeps the chosen hook and caption styles", () => {
    expect(validateCreate("video", form({ file: file("a.mp4"), hook_style: "lime", caption_style: "karaoke" })))
      .toEqual({ ok: true, input: { name: "a.mp4", hook_style: "lime", caption_style: "karaoke" } });
  });

  it("rejects an unknown style", () => {
    expect(validateCreate("video", form({ file: file("a.mp4"), hook_style: "neon" }))).toEqual({ ok: false, error: "Pick a hook style." });
    expect(validateCreate("video", form({ file: file("a.mp4"), caption_style: "neon" }))).toEqual({ ok: false, error: "Pick a caption style." });
  });

  it("rejects a missing video file", () => {
    expect(validateCreate("video", form({}))).toEqual({ ok: false, error: "Video must be mp4, mov, mkv or webm." });
  });

  it("needs a template", () => {
    expect(validateCreate("product", form({ file: file("a.png") }))).toEqual({ ok: false, error: "Pick a template." });
  });

  it("rejects the old categories", () => {
    expect(validateCreate("product", form({ file: file("a.png"), category: "product" }))).toEqual({ ok: false, error: "Pick a template." });
  });

  it("fashion: always 3 images, two back photos is too many", () => {
    const fd = (backs: string[]) => {
      const f = form({ file: file("front.jpg"), category: "fashion" });
      for (const b of backs) f.append("back", file(b));
      return validateCreate("product", f);
    };
    expect(fd(["back.jpg"])).toMatchObject({ ok: true, input: { n_variants: 3 } });
    expect(fd([])).toMatchObject({ ok: true, input: { n_variants: 3 } });
    expect(fd(["b1.jpg", "b2.jpg"])).toEqual({ ok: false, error: "Add only one back photo." });
  });

  it("web: up to 4 extra screens with image types", () => {
    const fd = (extras: string[]) => {
      const f = form({ file: file("home.png"), category: "web" });
      for (const e of extras) f.append("extra", file(e));
      return validateCreate("product", f);
    };
    expect(fd(["a.png", "b.png", "c.png", "d.png"])).toMatchObject({ ok: true });
    expect(fd(["a.png", "b.png", "c.png", "d.png", "e.png"])).toEqual({ ok: false, error: "Add up to 4 more screens." });
    expect(fd(["a.gif"])).toEqual({ ok: false, error: "Image must be jpg, png or webp." });
  });

  it("food ignores extra photos", () => {
    const f = form({ file: file("jar.png"), category: "food" });
    f.append("extra", file("a.gif"));
    expect(validateCreate("product", f)).toMatchObject({ ok: true });
  });

  it("a back photo left from the clothing template is not sent as a web screen", () => {
    const f = form({ file: file("home.png"), category: "web" });
    f.append("back", file("back.jpg"));
    expect(productExtras(f, "web")).toEqual([]);
  });

  it("rejects a product image with the wrong type", () => {
    expect(validateCreate("product", form({ file: file("a.gif"), category: "food" }))).toEqual({
      ok: false,
      error: "Image must be jpg, png or webp.",
    });
  });

  it("accepts a product with defaults", () => {
    expect(validateCreate("product", form({ file: file("jar.webp"), category: "food", props: " leaves " }))).toEqual({
      ok: true,
      input: { name: "jar.webp", category: "food", props: "leaves", n_variants: 2 },
    });
  });

  /** Carousel form; `rows` are [heading, detail] pairs, appended as repeated fields like the real form. */
  const carousel = (f: Record<string, string | File> = {}, rows: [string, string][] = [["List what must ship", ""], ["Review on Friday", "Move what slipped."]]) => {
    const fd = form({ username: "@flowdesk", topic: "Plan your week", ...f });
    for (const [h, d] of rows) { fd.append("point_heading", h); fd.append("point_detail", d); }
    return validateCreate("carousel", fd);
  };

  it("needs a carousel topic", () => {
    expect(carousel({ topic: "  " })).toEqual({ ok: false, error: "Add a topic." });
  });

  it("needs a plain username", () => {
    expect(carousel({ username: "@" })).toEqual({ ok: false, error: "Add your username." });
    expect(carousel({ username: "my name" })).toEqual({ ok: false, error: "Username: use letters, numbers, dots, dashes or underscores." });
  });

  it("needs 1 to 5 key points and skips empty rows", () => {
    expect(carousel({}, [[" ", ""]])).toEqual({ ok: false, error: "Add 1 to 5 key points." });
    expect(carousel({}, Array.from({ length: 6 }, (_, i): [string, string] => [`P${i}`, ""]))).toEqual({ ok: false, error: "Add 1 to 5 key points." });
    expect(carousel({}, [["", ""], ["", "only a detail"]])).toEqual({ ok: false, error: "Key point 2: add a heading." });
  });

  it("checks heading and detail limits", () => {
    expect(carousel({}, [["x".repeat(81), ""]])).toEqual({ ok: false, error: "Key point 1: keep the heading under 80 characters." });
    expect(carousel({}, [["Short", "y".repeat(221)]])).toEqual({ ok: false, error: "Key point 1: keep the detail under 220 characters." });
  });

  it("checks uploaded images", () => {
    expect(carousel({ photo: file("me.gif") })).toEqual({ ok: false, error: "me.gif: use a jpg, png or webp image." });
  });

  it("checks the numbers", () => {
    expect(carousel({ stat_value: "4", stat_label: "Tasks" })).toEqual({ ok: false, error: "Numbers: give at least 2 values, or none." });
    const fd = form({ username: "b", topic: "T", point_heading: "H", point_detail: "" });
    for (const v of ["4", "many"]) { fd.append("stat_value", v); fd.append("stat_label", "x"); }
    expect(validateCreate("carousel", fd)).toEqual({ ok: false, error: "Each number needs a numeric value, e.g. 40." });
  });

  it("accepts a carousel with defaults and passes optional fields through", () => {
    expect(carousel({ theme: "bold", goal: "educate", primary: "#000000", hook: " " })).toEqual({
      ok: true,
      input: { name: "Plan your week", topic: "Plan your week", brand_name: "flowdesk", handle: "@flowdesk", primary: "#ff5a1f", goal: "educate", theme: "bold",
        points: [{ heading: "List what must ship" }, { heading: "Review on Friday", detail: "Move what slipped." }] },
    });
    expect(carousel({ theme: "neon", goal: "explain" })).toMatchObject({ input: { theme: "editorial", goal: "tips" } });
  });
});

describe("pointRows", () => {
  it("keeps each image with its own row when an earlier row is empty", () => {
    const fd = new FormData();
    const img = new File(["x"], "b.png");
    for (const [h, i] of [["", new File([], "")], ["B", img]] as const) { fd.append("point_heading", h); fd.append("point_detail", ""); fd.append("point_image", i); }
    expect(pointRows(fd)).toEqual([{ row: 2, heading: "B", detail: "", image: img }]);
  });
});
