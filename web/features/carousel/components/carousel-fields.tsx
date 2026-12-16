"use client";

import { ArrowLeft, ArrowRight, Check, ImagePlus, LoaderCircle, PenLine, Plus, X } from "lucide-react";
import { useRef, useState } from "react";
import type { Draft } from "@/lib/carousel-draft";
import { Field } from "@/components/ui/field";
import { DETAIL_MAX, HEADING_MAX } from "@/mock/validate";

const glassInputClass =
  "w-full rounded-xl border border-white/10 bg-black/40 px-3.5 py-2 text-sm text-white placeholder:text-muted/60 outline-none backdrop-blur-md transition-all focus:border-lime/70 focus:bg-black/60 focus:ring-1 focus:ring-lime/40";

const GOALS = [
  { value: "tips", label: "Share tips" },
  { value: "launch", label: "Launch" },
  { value: "offer", label: "Offer" },
  { value: "educate", label: "Explain" },
];

/** Cover previews rendered by kairos_carousel itself (public/carousel-themes/<theme>.webp). */
const THEMES = [
  { value: "editorial", label: "Editorial", desc: "Clean publication aesthetic" },
  { value: "midnight", label: "Midnight", desc: "Dark tech & high contrast" },
  { value: "notebook", label: "Notebook", desc: "Handwritten notes & sketches" },
  { value: "bold", label: "Bold", desc: "Vibrant high-impact typography" },
];

const ACCEPT = "image/png,image/jpeg,image/webp";

/** Live "12/80" counter that turns red over the limit. */
function Count({ n, max }: { n: number; max: number }) {
  return <span className={`text-[11px] tabular-nums ${n > max ? "text-red-400" : "text-muted"}`}>{n}/{max}</span>;
}

/** Precise 3-star AI Sparkle icon matching the user's uploaded asset. */
export function AiSparkleIcon({ className, size = 16 }: { className?: string; size?: number }) {
  return (
    <svg
      viewBox="0 0 512 512"
      width={size}
      height={size}
      fill="currentColor"
      aria-hidden="true"
      className={className}
    >
      <path d="M 372.0 172.5 L 369.6 172.0 L 358.1 143.0 L 345.9 127.0 L 331.0 115.5 L 302.1 104.0 L 300.5 102.0 L 303.0 99.8 L 330.0 89.3 L 346.0 77.3 L 358.3 61.0 L 368.8 34.0 L 371.0 31.5 L 373.3 34.0 L 383.9 61.0 L 396.0 77.1 L 412.0 89.2 L 439.0 99.8 L 441.6 102.0 L 440.0 104.1 L 411.0 115.6 L 396.0 127.2 L 390.7 133.0 L 383.5 144.0 L 372.0 172.5 Z M 211.0 394.2 L 208.0 394.7 L 205.6 393.0 L 190.3 351.0 L 181.3 333.0 L 170.3 317.0 L 159.0 304.4 L 143.0 290.7 L 129.0 281.6 L 110.0 272.7 L 72.0 259.1 L 69.4 256.0 L 69.6 254.0 L 72.0 251.9 L 110.0 238.3 L 129.0 229.4 L 147.0 217.3 L 159.6 206.0 L 170.3 194.0 L 182.5 176.0 L 190.3 160.0 L 205.6 118.0 L 209.0 116.2 L 212.4 119.0 L 227.6 161.0 L 234.5 175.0 L 245.7 192.0 L 258.0 206.1 L 276.0 221.4 L 290.0 230.1 L 310.0 239.3 L 345.0 251.7 L 348.2 255.0 L 347.2 258.0 L 345.0 259.3 L 310.0 271.7 L 290.0 280.8 L 276.0 289.6 L 257.8 305.0 L 242.7 323.0 L 231.8 341.0 L 211.0 394.2 Z M 372.0 479.3 L 370.0 479.2 L 368.8 477.0 L 358.3 450.0 L 346.0 433.7 L 330.0 421.7 L 303.0 411.2 L 300.5 409.0 L 302.1 407.0 L 331.0 395.5 L 346.0 383.9 L 358.1 368.0 L 368.7 341.0 L 371.0 338.4 L 373.0 340.0 L 384.6 369.0 L 396.0 383.8 L 411.0 395.4 L 440.0 407.0 L 441.6 409.0 L 439.0 411.2 L 412.0 421.8 L 395.9 434.0 L 387.6 444.0 L 382.8 452.0 L 372.0 479.3 Z" />
    </svg>
  );
}

const MODES = [
  { value: "ai", label: "AI", hint: "Paste your notes. The AI writes a draft, then you edit it.", icon: AiSparkleIcon },
  { value: "manual", label: "Me", hint: "You type the topic and the points yourself.", icon: PenLine },
] as const;

interface Point { id: number; heading: string; detail: string; image?: string }
let nextId = 0;
const blank = (): Point => ({ id: nextId++, heading: "", detail: "" });

/** Small label + counter row above an input. */
function Label({ htmlFor, text, n, max }: { htmlFor: string; text: string; n: number; max: number }) {
  return (
    <div className="flex items-baseline justify-between">
      <label htmlFor={htmlFor} className="text-[11px] text-white/70">{text}</label>
      <Count n={n} max={max} />
    </div>
  );
}

/** The fields of kairos_carousel's brief (carousel/README.md). Names are read by mock/validate.ts. */
export function CarouselFields() {
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [selectedTheme, setSelectedTheme] = useState("editorial");
  const [points, setPoints] = useState<Point[]>(() => [blank()]);
  const edit = (id: number, p: Partial<Point>) => setPoints((ps) => ps.map((x) => (x.id === id ? { ...x, ...p } : x)));
  const box = useRef<HTMLDivElement>(null);
  const [photo, setPhoto] = useState<string | null>(null);
  const [covers, setCovers] = useState<string[]>([]);
  const [mode, setMode] = useState<"ai" | "manual">("ai");
  const [drafted, setDrafted] = useState(false);
  const [writing, setWriting] = useState(false);
  const [aiError, setAiError] = useState<string | null>(null);

  /** Asks the server route for a draft, then fills the fields so the user can edit before Generate. */
  async function writeWithAi() {
    const form = box.current?.closest("form");
    if (!form) return;
    const get = (n: string) => (form.elements.namedItem(n) as HTMLInputElement | null)?.value ?? "";
    setWriting(true);
    setAiError(null);
    const res = await fetch("/api/carousel/draft", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        summary: get("summary"),
        brand_name: get("username"),
        goal: (form.querySelector("[name=goal]:checked") as HTMLInputElement | null)?.value,
      }),
    }).catch(() => null);
    const data = await res?.json().catch(() => null);
    setWriting(false);
    if (!res?.ok) return setAiError(data?.detail ?? "The AI did not answer. Try again.");
    const d = data as Draft;
    const set = (n: string, v: string) => {
      const el = form.elements.namedItem(n) as HTMLInputElement | null;
      if (el) el.value = v;
    };
    set("topic", d.topic);
    set("hook", d.hook);
    set("tape", d.tape);
    set("problem", d.problem);
    set("cta_heading", d.cta.heading);
    set("cta_button", d.cta.button);
    form.querySelectorAll<HTMLInputElement>("[name=stat_value]").forEach((el, i) => {
      el.value = d.stats[i] ? String(d.stats[i].value) : "";
    });
    form.querySelectorAll<HTMLInputElement>("[name=stat_label]").forEach((el, i) => {
      el.value = d.stats[i]?.label ?? "";
    });
    setPoints(d.points.map((p) => ({ ...blank(), heading: p.heading, detail: p.detail })));
    form.querySelector("details[data-more]")?.setAttribute("open", "");
    setDrafted(true);
  }

  const STEPS = [
    { n: 1, label: "Template" },
    { n: 2, label: "Content" },
    { n: 3, label: "Brand" },
  ] as const;

  return (
    <div ref={box} data-hide-generate={step === 1 ? "" : undefined} className="space-y-4">
      {/* Step Navigator Bar (iOS Frosted Glass segmented control) */}
      <div className="flex items-center gap-1.5 rounded-2xl border border-white/10 bg-white/[0.03] p-1.5 backdrop-blur-2xl shadow-[inset_0_1px_0_0_rgba(255,255,255,0.08),0_4px_20px_rgba(0,0,0,0.35)]">
        {STEPS.map((s) => {
          const active = step === s.n;
          const done = step > s.n;
          return (
            <button
              key={s.n}
              type="button"
              onClick={() => setStep(s.n)}
              className={`flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-xl py-2 text-xs transition-all duration-200 ${active
                ? "border border-lime/40 bg-lime/10 text-lime font-bold shadow-[inset_0_1px_0_0_rgba(255,255,255,0.18)] backdrop-blur-md"
                : done
                  ? "text-lime/90 font-medium hover:bg-lime/[0.06]"
                  : "text-muted hover:text-white hover:bg-white/[0.04]"
                }`}
            >
              <span
                className={`grid size-4 place-items-center rounded-full text-[10px] font-bold ${active
                  ? "bg-lime text-black"
                  : done
                    ? "border border-lime/40 bg-lime/20 text-lime"
                    : "bg-white/10 text-muted"
                  }`}
              >
                {done ? "✓" : s.n}
              </span>
              <span>{s.label}</span>
            </button>
          );
        })}
      </div>

      {/* STEP 1: Choose Template (Start Here) */}
      <div className={step === 1 ? "space-y-4" : "hidden"}>
        <div>
          <h2 className="text-xs font-bold uppercase tracking-wider text-muted">
            Step 1 · Choose Design Template
          </h2>
          <p className="mt-0.5 text-xs text-white/70">
            Select the visual foundation for your carousel slides.
          </p>
        </div>

        <fieldset>
          <legend className="sr-only">Design Template</legend>
          <div className="grid grid-cols-2 gap-2.5">
            {THEMES.map((t) => {
              const on = selectedTheme === t.value;
              return (
                <label
                  key={t.value}
                  className={`group/card relative cursor-pointer overflow-hidden rounded-2xl border p-2.5 text-center transition-all ${on
                    ? "border-lime/50 bg-lime/[0.04] backdrop-blur-md shadow-[inset_0_1px_0_0_rgba(255,255,255,0.16),0_4px_16px_rgba(0,0,0,0.35)] ring-1 ring-lime/30"
                    : "border-white/10 bg-white/[0.02] backdrop-blur-sm hover:border-white/20 hover:bg-white/[0.05]"
                    }`}
                >
                  <input
                    type="radio"
                    name="theme"
                    value={t.value}
                    checked={on}
                    onChange={() => setSelectedTheme(t.value)}
                    className="sr-only"
                  />
                  {/* eslint-disable-next-line @next/next/no-img-element -- static theme cover */}
                  <img
                    src={`/carousel-themes/${t.value}.webp`}
                    alt={t.label}
                    width={720}
                    height={900}
                    loading="eager"
                    className="mb-2.5 aspect-[4/5] w-full rounded-xl object-cover shadow-sm transition-transform duration-200 group-hover/card:scale-102"
                  />
                  <div className="flex items-center justify-between px-1 text-left">
                    <div>
                      <b className="block text-xs font-bold text-white">{t.label}</b>
                      <span className="block text-[10px] text-muted leading-tight">{t.desc}</span>
                    </div>
                    {on && (
                      <span className="grid size-4 shrink-0 place-items-center rounded-full bg-lime text-[10px] font-black text-black">
                        ✓
                      </span>
                    )}
                  </div>
                </label>
              );
            })}
          </div>
        </fieldset>

        <div className="flex pt-1">
          <button
            type="button"
            onClick={() => setStep(2)}
            className="flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-xl border border-lime/40 bg-lime/10 backdrop-blur-md py-2.5 text-xs font-bold text-lime shadow-[inset_0_1px_0_0_rgba(255,255,255,0.16)] hover:bg-lime/20 transition-all"
          >
            <span>Next: Write Content</span>
            <ArrowRight className="size-3.5" />
          </button>
        </div>
      </div>

      {/* STEP 2: Content & Writing Mode */}
      <div className={step === 2 ? "space-y-4" : "hidden"}>
        {/* Dedicated Tactile Toggle (iOS Frosted Glass) */}
        <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-3.5 backdrop-blur-2xl shadow-[inset_0_1px_0_0_rgba(255,255,255,0.08),0_8px_32px_rgba(0,0,0,0.37)] space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-white">Who writes the slides?</span>
            <span className="text-[10px] uppercase tracking-wider text-muted font-medium">Mode</span>
          </div>

          {/* iOS Frosted Glass Pill Toggle */}
          <div className="relative flex rounded-full border border-white/10 bg-black/40 backdrop-blur-xl p-1 shadow-[inset_0_2px_4px_rgba(0,0,0,0.6)]">
            {MODES.map((m) => {
              const active = mode === m.value;
              return (
                <label
                  key={m.value}
                  className={`relative z-10 flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-full py-2 text-xs transition-all duration-200 ${active
                    ? "border border-lime/40 bg-lime/10 backdrop-blur-md text-lime font-bold shadow-[inset_0_1px_0_0_rgba(255,255,255,0.18),0_2px_8px_rgba(0,0,0,0.4)]"
                    : "text-muted hover:text-white font-medium"
                    }`}
                >
                  <input
                    type="radio"
                    name="mode"
                    value={m.value}
                    checked={active}
                    onChange={() => setMode(m.value)}
                    className="sr-only"
                  />
                  <m.icon size={13} className={active ? "text-lime" : ""} />
                  <span>{m.label}</span>
                </label>
              );
            })}
          </div>

          <p className="text-[11px] text-muted leading-tight">
            {MODES.find((m) => m.value === mode)?.hint}
          </p>
        </div>

        {/* Goal Selector (iOS Frosted Glass pill style) */}
        <fieldset className="space-y-1.5">
          <legend className="text-xs font-medium text-white/85">Goal</legend>
          <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
            {GOALS.map((g) => (
              <label
                key={g.value}
                className="cursor-pointer rounded-xl border border-white/10 bg-white/[0.03] backdrop-blur-md px-2.5 py-2 text-center text-xs text-muted transition-all hover:border-white/20 hover:text-white has-checked:border-lime/40 has-checked:bg-lime/10 has-checked:text-lime has-checked:font-bold has-checked:shadow-[inset_0_1px_0_0_rgba(255,255,255,0.18)] has-[:focus-visible]:border-lime"
              >
                <input type="radio" name="goal" value={g.value} defaultChecked={g.value === "tips"} className="sr-only" />
                {g.label}
              </label>
            ))}
          </div>
        </fieldset>

        {/* AI Notes and Drafting Box (Frosted Glass without colored glow) */}
        {mode === "ai" && (
          <div className="space-y-3 rounded-2xl border border-lime/30 bg-lime/[0.03] backdrop-blur-2xl p-4 shadow-[inset_0_1px_0_0_rgba(255,255,255,0.12),0_8px_24px_rgba(0,0,0,0.3)]">
            <Field label="Your notes" htmlFor="summary">
              <textarea
                id="summary"
                name="summary"
                rows={4}
                maxLength={3000}
                className={`${glassInputClass} resize-none`}
                placeholder="Paste notes, a post or a few facts. The AI writes the slides from them."
              />
            </Field>
            <button
              type="button"
              onClick={writeWithAi}
              disabled={writing}
              className="flex items-center gap-1.5 rounded-xl bg-lime px-3.5 py-2 text-xs font-bold text-black shadow-sm hover:bg-lime/90 disabled:opacity-60 transition-all cursor-pointer"
            >
              {writing ? <LoaderCircle size={14} className="animate-spin text-black" /> : <AiSparkleIcon size={14} />}
              {writing ? "Writing… (about 30 s)" : drafted ? "Write again" : "Write draft with AI"}
            </button>
            {aiError && <p role="alert" className="text-xs text-red-400 font-medium">{aiError}</p>}
            {drafted && !aiError && (
              <p className="text-xs text-lime font-medium flex items-center gap-1.5">
                <Check className="size-3.5" /> Draft ready! Check and edit it below.
              </p>
            )}
          </div>
        )}

        {/* Slide points and topic (kept in DOM so AI can fill) */}
        <div hidden={mode === "ai" && !drafted} className="space-y-3">
          <Field label="Topic" htmlFor="topic">
            <input id="topic" name="topic" placeholder="e.g. Plan your week in 10 minutes" className={glassInputClass} />
          </Field>
          <div className="space-y-1">
            <span className="text-xs font-medium text-white/85">
              Cover photos <span className="font-normal text-muted">(optional, up to 3 products)</span>
            </span>
            <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-dashed border-white/20 bg-black/30 p-2 text-xs text-muted hover:text-white hover:border-white/30 transition-all">
              {covers.length ? (
                covers.map((u) => (
                  // eslint-disable-next-line @next/next/no-img-element -- local blob preview
                  <img key={u} src={u} alt="" className="size-10 rounded-lg object-cover" />
                ))
              ) : (
                <ImagePlus size={14} />
              )}
              {covers.length ? "Change photos" : "Choose product photos. A plain background is removed for you."}
              <input
                name="cover_image"
                type="file"
                accept={ACCEPT}
                multiple
                aria-label="Cover photos"
                className="sr-only"
                onChange={(e) => setCovers([...(e.target.files ?? [])].slice(0, 3).map((f) => URL.createObjectURL(f)))}
              />
            </label>
          </div>

          <fieldset className="space-y-2.5">
            <legend className="text-xs font-medium text-white/85">Key points</legend>
            {points.map((p, i) => (
              <div key={p.id} className="space-y-2 rounded-2xl border border-white/10 bg-white/[0.03] backdrop-blur-md p-3.5 shadow-sm">
                <div className="flex items-center gap-2">
                  <div className="flex-1">
                    <Label htmlFor={`ph${p.id}`} text={`Point ${i + 1} heading`} n={p.heading.length} max={HEADING_MAX} />
                  </div>
                  {points.length > 1 && (
                    <button
                      type="button"
                      aria-label={`Remove point ${i + 1}`}
                      onClick={() => setPoints((ps) => ps.filter((x) => x.id !== p.id))}
                      className="cursor-pointer text-muted hover:text-white transition-colors"
                    >
                      <X size={14} />
                    </button>
                  )}
                </div>
                <div>
                  <input
                    id={`ph${p.id}`}
                    name="point_heading"
                    value={p.heading}
                    onChange={(e) => edit(p.id, { heading: e.target.value })}
                    placeholder={["List what must ship", "Block time for deep work", "Review on Friday"][i] ?? "Short heading"}
                    className={glassInputClass}
                  />
                </div>
                <details open={p.detail || p.image ? true : undefined} className="[&_summary]:cursor-pointer">
                  <summary className="text-[11px] text-muted hover:text-white">Detail and image</summary>
                  <div className="mt-2 space-y-2">
                    <div className="space-y-1">
                      <Label htmlFor={`pd${p.id}`} text="Detail" n={p.detail.length} max={DETAIL_MAX} />
                      <textarea
                        id={`pd${p.id}`}
                        name="point_detail"
                        rows={2}
                        value={p.detail}
                        onChange={(e) => edit(p.id, { detail: e.target.value })}
                        placeholder="What to do, or why it matters."
                        className={`${glassInputClass} resize-none`}
                      />
                    </div>
                    <div className="space-y-1">
                      <span className="text-[11px] text-white/70">Image</span>
                      <label className="flex cursor-pointer items-center gap-1.5 rounded-xl border border-dashed border-white/20 bg-black/30 px-3 py-2 text-xs text-muted hover:text-white hover:border-white/30 transition-all">
                        <ImagePlus size={14} /> {p.image ?? "Choose image"}
                        <input
                          name="point_image"
                          type="file"
                          accept={ACCEPT}
                          aria-label={`Point ${i + 1} image`}
                          className="sr-only"
                          onChange={(e) => edit(p.id, { image: e.target.files?.[0]?.name })}
                        />
                      </label>
                    </div>
                  </div>
                </details>
              </div>
            ))}
            {points.length < 5 && (
              <button
                type="button"
                onClick={() => setPoints((ps) => [...ps, blank()])}
                className="flex cursor-pointer items-center gap-1.5 text-xs font-semibold text-lime hover:underline"
              >
                <Plus size={14} /> Add point
              </button>
            )}
          </fieldset>
        </div>

        <div className="flex gap-2 pt-1">
          <button
            type="button"
            onClick={() => setStep(1)}
            className="flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-xl border border-white/10 bg-white/[0.04] backdrop-blur-md py-2.5 text-xs font-bold text-white hover:bg-white/[0.08] hover:border-white/20 transition-all"
          >
            <ArrowLeft className="size-3.5" />
            <span>Template</span>
          </button>
          <button
            type="button"
            onClick={() => setStep(3)}
            className="flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-xl border border-lime/40 bg-lime/10 backdrop-blur-md py-2.5 text-xs font-bold text-lime shadow-[inset_0_1px_0_0_rgba(255,255,255,0.16)] hover:bg-lime/20 transition-all"
          >
            <span>Next: Brand</span>
            <ArrowRight className="size-3.5" />
          </button>
        </div>
      </div>

      {/* STEP 3: Brand & Details */}
      <div className={step === 3 ? "space-y-4" : "hidden"}>
        <div>
          <h2 className="text-xs font-bold uppercase tracking-wider text-muted">
            Step 3 · Brand & Creator Details
          </h2>
          <p className="mt-0.5 text-xs text-white/70">
            Personalize the footer and closing CTA slide.
          </p>
        </div>

        {/* You (Profile) */}
        <div className="rounded-2xl border border-white/10 bg-white/[0.03] backdrop-blur-xl p-4 space-y-3 shadow-sm">
          <span className="text-xs font-bold text-white block">Author Profile</span>
          <div className="flex items-center gap-3">
            <label className="flex shrink-0 cursor-pointer flex-col items-center gap-1 text-[11px] text-muted hover:text-white">
              <span className="grid size-12 place-items-center overflow-hidden rounded-full border border-dashed border-white/25 bg-black/40 backdrop-blur-md">
                {/* eslint-disable-next-line @next/next/no-img-element -- local blob preview */}
                {photo ? <img src={photo} alt="" className="size-full object-cover" /> : <ImagePlus size={18} />}
              </span>
              Photo
              <input
                name="photo"
                type="file"
                accept={ACCEPT}
                className="sr-only"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  setPhoto(f ? URL.createObjectURL(f) : null);
                }}
              />
            </label>
            <div className="flex-1">
              <Field label="Username" htmlFor="username">
                <input
                  id="username"
                  name="username"
                  placeholder="@yourname"
                  maxLength={40}
                  autoComplete="username"
                  className={glassInputClass}
                />
              </Field>
            </div>
          </div>
        </div>

        {/* More options: CTA, stats, closing */}
        <details data-more className="rounded-2xl border border-white/10 bg-white/[0.03] backdrop-blur-xl p-4 [&_summary]:cursor-pointer shadow-sm">
          <summary className="text-xs font-bold text-white">More options (Closing slide & Stats)</summary>
          <div className="mt-3 space-y-3">
            <Field label="Problem" htmlFor="problem">
              <input id="problem" name="problem" placeholder="e.g. Monday starts with a blank page and a full inbox." className={glassInputClass} />
            </Field>
            <label className="flex items-center gap-2 text-xs text-white/85">
              <input type="checkbox" name="illustrate" value="1" defaultChecked className="accent-lime" />
              Draw a picture of the problem with AI <span className="text-muted">(about $0.05)</span>
            </label>
            <div className="grid gap-3 sm:grid-cols-[1fr_12rem]">
              <Field label="Cover line" hint="==word== is highlighted" htmlFor="hook">
                <input id="hook" name="hook" placeholder="e.g. Plan your week in ==10 minutes==" className={glassInputClass} />
              </Field>
              <Field label="Cover button" htmlFor="tape">
                <input id="tape" name="tape" maxLength={30} placeholder="Here's how" className={glassInputClass} />
              </Field>
            </div>
            <label className="flex items-center gap-2 text-xs text-white/85">
              <input type="checkbox" name="overview" value="1" className="accent-lime" />
              Add an &quot;At a glance&quot; slide that lists every point
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Your name" htmlFor="person"><input id="person" name="person" maxLength={40} placeholder="Morgan Maxwell" className={glassInputClass} /></Field>
              <Field label="Website" htmlFor="site"><input id="site" name="site" maxLength={60} placeholder="flowdesk.app" className={glassInputClass} /></Field>
            </div>
            <fieldset className="space-y-1.5">
              <legend className="text-xs font-medium text-white/85">Chart numbers <span className="font-normal text-muted">(2 to 3)</span></legend>
              {[0, 1, 2].map((i) => (
                <div key={i} className="grid grid-cols-[5rem_1fr] gap-2">
                  <div className="space-y-1">
                    <label htmlFor={`sv${i}`} className="text-[11px] text-white/70">Number {i + 1}</label>
                    <input id={`sv${i}`} name="stat_value" inputMode="decimal" placeholder={["40", "12", "3"][i]} className={glassInputClass} />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor={`sl${i}`} className="text-[11px] text-white/70">Label {i + 1}</label>
                    <input id={`sl${i}`} name="stat_label" maxLength={30} placeholder={["Tasks a day", "Focus hours", "Meetings"][i]} className={glassInputClass} />
                  </div>
                </div>
              ))}
            </fieldset>
            <div className="grid gap-3 sm:grid-cols-[1fr_12rem]">
              <Field label="Closing line" htmlFor="cta_heading"><input id="cta_heading" name="cta_heading" maxLength={80} placeholder="Want more like this?" className={glassInputClass} /></Field>
              <Field label="Button" htmlFor="cta_button"><input id="cta_button" name="cta_button" maxLength={40} placeholder="Follow for more" className={glassInputClass} /></Field>
            </div>
          </div>
        </details>

        <div className="flex gap-2 pt-1">
          <button
            type="button"
            onClick={() => setStep(2)}
            className="flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-xl border border-white/10 bg-white/[0.04] backdrop-blur-md py-2.5 text-xs font-bold text-white hover:bg-white/[0.08] hover:border-white/20 transition-all"
          >
            <ArrowLeft className="size-3.5" />
            <span>Back to Content</span>
          </button>
        </div>

        <div className="rounded-2xl border border-lime/30 bg-lime/[0.04] backdrop-blur-xl p-3.5 text-center shadow-[inset_0_1px_0_0_rgba(255,255,255,0.12)]">
          <p className="text-xs font-bold text-lime flex items-center justify-center gap-1.5">
            <Check className="size-4" />
            Ready! Click Generate below to render slides.
          </p>
        </div>
      </div>
    </div>
  );
}
