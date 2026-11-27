import { describe, expect, it } from "vitest";
import { productExtras, validateCreate } from "./validate";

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
    expect(validateCreate("video", form({ file: file("a.MP4") }))).toEqual({ ok: true, input: { name: "a.MP4" } });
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

  it("fashion: one back photo gives 3 images, none gives 2, two is too many", () => {
    const fd = (backs: string[]) => {
      const f = form({ file: file("front.jpg"), category: "fashion" });
      for (const b of backs) f.append("back", file(b));
      return validateCreate("product", f);
    };
    expect(fd(["back.jpg"])).toMatchObject({ ok: true, input: { n_variants: 3 } });
    expect(fd([])).toMatchObject({ ok: true, input: { n_variants: 2 } });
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
      input: { name: "jar.webp", category: "food", props: "leaves", n_variants: 3 },
    });
  });

  it("needs a carousel topic, text or source", () => {
    expect(validateCreate("carousel", form({ topic: "  " }))).toEqual({ ok: false, error: "Add a topic, text or a source video." });
  });

  it("accepts a carousel topic", () => {
    expect(validateCreate("carousel", form({ topic: "Funding tips" }))).toEqual({ ok: true, input: { name: "Funding tips", topic: "Funding tips" } });
  });
});
