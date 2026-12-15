"use client";

import { useEffect, useRef } from "react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { SHOWCASE } from "./showcase";
import { BeforeAfterToggle, Cta, Faq, Features, Footer, Hero, HowItWorks, Intro, Marquee, Nav, Results, Stats } from "./sections";
import "./landing.css";

gsap.registerPlugin(ScrollTrigger);

const pad = (n: number) => String(n).padStart(2, "0");

/** Wrap each word of a heading in a mask so it can slide up. Runs once per element. */
function splitWords(el: HTMLElement) {
  if (el.dataset.split) return;
  el.dataset.split = "1";
  const walk = (node: Node) => {
    Array.from(node.childNodes).forEach((n) => {
      if (n.nodeType === Node.TEXT_NODE) {
        const frag = document.createDocumentFragment();
        (n.textContent ?? "").split(/(\s+)/).forEach((part) => {
          if (!part) return;
          if (/^\s+$/.test(part)) return frag.append(" ");
          const wd = document.createElement("span");
          wd.className = "wd";
          const inner = document.createElement("span");
          inner.textContent = part;
          wd.append(inner);
          frag.append(wd);
        });
        n.replaceWith(frag);
      } else if (n.nodeType === Node.ELEMENT_NODE && (n as Element).tagName !== "BR") walk(n);
    });
  };
  walk(el);
}

export function Landing() {
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = root.current!;
    const $ = <T extends Element = HTMLElement>(s: string) => el.querySelector<T>(s as string) as T | null;
    const $$ = <T extends Element = HTMLElement>(s: string) => Array.from(el.querySelectorAll<T>(s));
    const off: Array<() => void> = [];
    const on = <K extends keyof HTMLElementEventMap>(t: EventTarget, ev: K | string, fn: (e: HTMLElementEventMap[K]) => void, opts?: AddEventListenerOptions) => {
      t.addEventListener(ev, fn as EventListener, opts);
      off.push(() => t.removeEventListener(ev, fn as EventListener));
    };

    // ---- Nav: shrink after the hero, hide while scrolling down. -------------
    const nav = $(".nav");
    let lastY = window.scrollY;
    on(window, "scroll", () => {
      const y = window.scrollY;
      nav?.classList.toggle("small", y > 80);
      nav?.classList.toggle("hide", y > 500 && y > lastY + 2);
      if (y < lastY - 2) nav?.classList.remove("hide");
      lastY = y;
    }, { passive: true });

    // ---- Before/after toggle (works without motion too). -------------------
    const tg = $(".tg");
    const knob = $<HTMLButtonElement>(".tg-knob");
    const setTg = (s: "before" | "after") => {
      if (!tg) return;
      tg.dataset.state = s;
      knob?.setAttribute("aria-pressed", String(s === "after"));
    };
    if (knob) on(knob, "click", () => setTg(tg?.dataset.state === "after" ? "before" : "after"));
    $$<HTMLButtonElement>(".tg-lbl").forEach((b) => on(b, "click", () => setTg(b.dataset.to as "before" | "after")));

    // ---- Real results slider. -----------------------------------------------
    const ba = $(".ba");
    const handle = $(".ba-handle");
    let pos = 50;
    let userTouched = false;
    const setPos = (p: number) => {
      pos = Math.max(0, Math.min(100, p));
      ba?.style.setProperty("--pos", `${pos}%`);
      handle?.setAttribute("aria-valuenow", String(Math.round(pos)));
    };
    let cur = 0;
    const show = (i: number) => {
      const p = SHOWCASE[i];
      if (!p || !ba) return;
      cur = i;
      const before = $<HTMLImageElement>(".ba-before");
      const after = $<HTMLImageElement>(".ba-after img");
      gsap.fromTo([before, after], { opacity: 0.2, scale: 1.04 }, { opacity: 1, scale: 1, duration: 0.7, ease: "power3.out" });
      if (before) { before.src = p.before; before.alt = `Before: ${p.title}`; }
      if (after) { after.src = p.after; after.alt = `After: ${p.title}`; }
      const set = (s: string, v: string) => { const n = $(s); if (n) n.textContent = v; };
      set(".ba-module", p.module);
      set(".ba-title", p.title);
      set(".ba-note", p.note);
      set(".ba-count b", pad(i + 1));
      gsap.fromTo(".ba-side > *:not(.ba-thumbs)", { y: 14, opacity: 0 }, { y: 0, opacity: 1, stagger: 0.05, duration: 0.5, ease: "power3.out" });
      $$(".ba-thumb").forEach((t, k) => t.classList.toggle("on", k === i));
      sweep();
    };
    let sweepTween: gsap.core.Tween | null = null;
    const sweep = () => {
      sweepTween?.kill();
      if (userTouched || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      const o = { p: 88 };
      setPos(88);
      sweepTween = gsap.to(o, { p: 12, duration: 1.6, ease: "power2.inOut", yoyo: true, repeat: 1, delay: 0.3, onUpdate: () => setPos(o.p), onComplete: () => { gsap.to(o, { p: 50, duration: 0.8, ease: "power2.out", onUpdate: () => setPos(o.p) }); } });
    };
    if (ba) {
      let dragging = false;
      const fromEvent = (e: PointerEvent) => {
        const r = ba.getBoundingClientRect();
        setPos(((e.clientX - r.left) / r.width) * 100);
      };
      on(ba, "pointerdown", (e: PointerEvent) => {
        dragging = true;
        userTouched = true;
        sweepTween?.kill();
        ba.classList.add("drag");
        ba.setPointerCapture(e.pointerId);
        fromEvent(e);
      });
      on(ba, "pointermove", (e: PointerEvent) => dragging && fromEvent(e));
      const end = () => { dragging = false; ba.classList.remove("drag"); };
      on(ba, "pointerup", end);
      on(ba, "pointercancel", end);
    }
    if (handle) on(handle, "keydown", (e: KeyboardEvent) => {
      const step = e.shiftKey ? 10 : 4;
      if (e.key === "ArrowLeft") setPos(pos - step);
      else if (e.key === "ArrowRight") setPos(pos + step);
      else if (e.key === "Home") setPos(0);
      else if (e.key === "End") setPos(100);
      else return;
      e.preventDefault();
      userTouched = true;
      sweepTween?.kill();
    });

    // Autoplay through pairs with a progress bar on the active thumb.
    let auto: gsap.core.Tween | null = null;
    const runAuto = () => {
      auto?.kill();
      if (SHOWCASE.length < 2) return;
      const bar = $$(".ba-thumb i")[cur];
      $$(".ba-thumb i").forEach((b) => gsap.set(b, { scaleX: 0 }));
      auto = gsap.fromTo(bar, { scaleX: 0 }, { scaleX: 1, duration: 7, ease: "none", onComplete: () => { show((cur + 1) % SHOWCASE.length); runAuto(); } });
    };
    $$<HTMLButtonElement>(".ba-thumb").forEach((t) =>
      on(t, "click", () => { show(Number(t.dataset.i)); runAuto(); }),
    );

    // ---- How it works stepper. ---------------------------------------------
    const items = $$(".how-item");
    const scenes = $$(".how-scene");
    const pills = $$(".how-pills span");
    let step = 0;
    let stepTween: gsap.core.Tween | null = null;
    const goStep = (i: number, autoRun = true) => {
      step = i;
      items.forEach((n, k) => n.classList.toggle("on", k === i));
      scenes.forEach((n, k) => n.classList.toggle("on", k === i));
      pills.forEach((n, k) => n.classList.toggle("on", k === i));
      stepTween?.kill();
      $$(".how-prog").forEach((b) => gsap.set(b, { scaleX: 0 }));
      if (!autoRun) return;
      stepTween = gsap.fromTo(items[i].querySelector(".how-prog"), { scaleX: 0 }, { scaleX: 1, duration: 4.2, ease: "none", onComplete: () => goStep((step + 1) % items.length) });
    };
    items.forEach((n, k) => {
      const b = n.querySelector("button");
      if (b) on(b, "click", () => goStep(k));
    });

    // ---- Magnetic pills and the hover spotlight. ---------------------------
    $$(".magnetic").forEach((m) => {
      const xTo = gsap.quickTo(m, "x", { duration: 0.5, ease: "power3.out" });
      const yTo = gsap.quickTo(m, "y", { duration: 0.5, ease: "power3.out" });
      on(m, "pointermove", (e: PointerEvent) => {
        const r = m.getBoundingClientRect();
        const dx = e.clientX - r.left;
        const dy = e.clientY - r.top;
        m.style.setProperty("--mx", `${dx}px`);
        m.style.setProperty("--my", `${dy}px`);
        xTo((dx - r.width / 2) * 0.18);
        yTo((dy - r.height / 2) * 0.3);
      });
      on(m, "pointerleave", () => { xTo(0); yTo(0); });
    });

    // ---- Card tilt. ----------------------------------------------------------
    $$(".card").forEach((c) => {
      on(c, "pointermove", (e: PointerEvent) => {
        const r = c.getBoundingClientRect();
        const px = (e.clientX - r.left) / r.width - 0.5;
        const py = (e.clientY - r.top) / r.height - 0.5;
        gsap.to(c, { rotateY: px * 6, rotateX: -py * 6, transformPerspective: 900, duration: 0.5, ease: "power2.out" });
      });
      on(c, "pointerleave", () => gsap.to(c, { rotateX: 0, rotateY: 0, duration: 0.7, ease: "power3.out" }));
    });

    // ---- Motion. -----------------------------------------------------------
    const mm = gsap.matchMedia();
    mm.add("(prefers-reduced-motion: no-preference)", () => {
      // Intro: logo, then the three brand panels wipe up.
      const intro = gsap.timeline({ defaults: { ease: "expo.inOut" } });
      intro
        .from(".intro-mark", { scale: 0.6, opacity: 0, rotate: -10, duration: 0.7, ease: "back.out(1.8)" })
        .to(".intro-mark", { y: -30, opacity: 0, duration: 0.45, ease: "power3.in" }, "+=0.35")
        .to(".ip-c", { yPercent: -100, duration: 0.9 }, "<0.1")
        .to(".ip-l", { yPercent: -100, duration: 0.9 }, "<0.1")
        .to(".ip-b", { yPercent: -100, duration: 0.9 }, "<0.1")
        .set(".intro", { display: "none" })
        .from(".nav-in", { y: -40, opacity: 0, duration: 0.9, ease: "power4.out" }, "-=0.6")
        .from(".hero-title .w, .hero-k", { yPercent: 110, opacity: 0, rotate: 4, stagger: 0.06, duration: 1, ease: "power4.out" }, "<")
        .from(".hero-k", { rotate: -40, scale: 0.4, duration: 1.1, ease: "elastic.out(1, 0.6)" }, "<0.2")
        .from(".hero-sub, .hero-cta > *, .hero-trust li", { y: 24, opacity: 0, stagger: 0.06, duration: 0.8, ease: "power3.out" }, "<0.2")
        .from(".hero-app", { y: 160, opacity: 0, rotateX: 28, duration: 1.4, ease: "power4.out" }, "<0.1")
        .from(".float", { scale: 0.6, opacity: 0, stagger: 0.1, duration: 0.7, ease: "back.out(2)" }, "-=0.7")
        .from(".why-bar i", { scaleX: 0, stagger: 0.08, duration: 1, ease: "power3.out" }, "<")
        .from(".app-clip", { y: 20, opacity: 0, stagger: 0.07, duration: 0.6, ease: "power3.out" }, "<");

      // Hero app tilts back and flattens as you scroll.
      gsap.fromTo(".hero-app", { rotateX: 16 }, { rotateX: 0, scale: 1.02, ease: "none", scrollTrigger: { trigger: ".hero-stage", start: "top 85%", end: "top 20%", scrub: true } });
      gsap.to(".f1", { y: -80, ease: "none", scrollTrigger: { trigger: ".hero-stage", start: "top bottom", end: "bottom top", scrub: true } });
      gsap.to(".f2", { y: -140, ease: "none", scrollTrigger: { trigger: ".hero-stage", start: "top bottom", end: "bottom top", scrub: true } });
      gsap.to(".f3", { y: -60, ease: "none", scrollTrigger: { trigger: ".hero-stage", start: "top bottom", end: "bottom top", scrub: true } });
      gsap.to(".blob", { yPercent: (i) => [40, -30, 20][i], ease: "none", scrollTrigger: { trigger: ".hero", start: "top top", end: "bottom top", scrub: true } });

      // Scroll progress.
      gsap.to(".sprog", { scaleX: 1, ease: "none", scrollTrigger: { start: 0, end: "max", scrub: 0.3 } });

      // Headings: masked word rise.
      $$(".split").forEach((h) => {
        splitWords(h);
        gsap.from(h.querySelectorAll(".wd > span"), { yPercent: 110, rotate: 3, stagger: 0.05, duration: 1, ease: "power4.out", scrollTrigger: { trigger: h, start: "top 85%" } });
      });
      $$(".sec-head .lead, .sec-head .badge, .sec-aside, .how-copy > .badge, .how-copy > .lead, .faq-side .lead").forEach((n) =>
        gsap.from(n, { y: 26, opacity: 0, duration: 0.9, ease: "power3.out", scrollTrigger: { trigger: n, start: "top 88%" } }),
      );

      // Toggle card rises in, then flips to "after" once on first view.
      gsap.from(".tg", { y: 80, opacity: 0, scale: 0.96, duration: 1.2, ease: "power4.out", scrollTrigger: { trigger: ".tg", start: "top 80%", onEnter: () => gsap.delayedCall(1.6, () => setTg("after")), once: true } });

      // Results section: grows from the sides.
      gsap.from(".results", { clipPath: "inset(6% 4% 6% 4% round 48px)", ease: "none", scrollTrigger: { trigger: ".results", start: "top bottom", end: "top 25%", scrub: true } });
      gsap.from(".ba", { y: 70, opacity: 0, duration: 1.1, ease: "power4.out", scrollTrigger: { trigger: ".ba-stage", start: "top 80%", onEnter: () => { sweep(); runAuto(); }, once: true } });
      gsap.from(".ba-side", { x: 60, opacity: 0, duration: 1.1, ease: "power4.out", scrollTrigger: { trigger: ".ba-stage", start: "top 80%" } });

      gsap.from(".mock", { y: 80, opacity: 0, stagger: 0.12, duration: 1.1, ease: "power4.out", scrollTrigger: { trigger: ".mocks", start: "top 85%" } });
      gsap.from(".mock-head > *", { y: 30, opacity: 0, stagger: 0.08, duration: 0.9, ease: "power3.out", scrollTrigger: { trigger: ".mock-head", start: "top 88%" } });

      // Bento: staggered rise.
      gsap.from(".reveal-card", { y: 90, opacity: 0, stagger: 0.09, duration: 1.1, ease: "power4.out", scrollTrigger: { trigger: ".bento", start: "top 82%" } });
      gsap.from(".bar-row i", { scaleX: 0, stagger: 0.08, duration: 1.2, ease: "power3.out", scrollTrigger: { trigger: ".c-score", start: "top 80%" } });

      // How it works: start the stepper once visible.
      gsap.from(".how-vis", { y: 80, opacity: 0, scale: 0.94, duration: 1.2, ease: "power4.out", scrollTrigger: { trigger: ".how", start: "top 75%", onEnter: () => goStep(0), once: true } });
      gsap.from(".how-item", { x: -40, opacity: 0, stagger: 0.1, duration: 0.9, ease: "power3.out", scrollTrigger: { trigger: ".how-list", start: "top 85%" } });

      // Stats: rise and count up.
      gsap.from(".st", { y: 80, opacity: 0, stagger: 0.1, duration: 1.1, ease: "power4.out", scrollTrigger: { trigger: ".stat-grid", start: "top 82%" } });
      $$(".count").forEach((c) => {
        const o = { v: 0 };
        gsap.to(o, { v: Number(c.dataset.to), duration: 1.8, ease: "power3.out", snap: { v: 1 }, onUpdate: () => { c.textContent = String(o.v); }, scrollTrigger: { trigger: c, start: "top 90%" } });
      });

      gsap.from(".faq-list details, .ask", { y: 40, opacity: 0, stagger: 0.07, duration: 0.9, ease: "power3.out", scrollTrigger: { trigger: ".faq", start: "top 78%" } });

      // CTA: K marks drift, block scales in.
      gsap.from(".cta", { scale: 0.92, borderRadius: 120, ease: "none", scrollTrigger: { trigger: ".cta", start: "top bottom", end: "top 40%", scrub: true } });
      gsap.to(".k1", { rotate: 8, y: -80, ease: "none", scrollTrigger: { trigger: ".cta", start: "top bottom", end: "bottom top", scrub: true } });
      gsap.to(".k2", { rotate: -10, y: 80, ease: "none", scrollTrigger: { trigger: ".cta", start: "top bottom", end: "bottom top", scrub: true } });
      gsap.from(".foot-card > *", { y: 40, opacity: 0, stagger: 0.08, duration: 0.9, ease: "power3.out", scrollTrigger: { trigger: ".foot", start: "top 90%" } });
    });
    mm.add("(prefers-reduced-motion: reduce)", () => {
      goStep(0, false);
      $$(".count").forEach((c) => { c.textContent = c.dataset.to ?? ""; });
    });

    return () => {
      off.forEach((f) => f());
      auto?.kill();
      stepTween?.kill();
      sweepTween?.kill();
      mm.revert();
    };
  }, []);

  return (
    <div className="ld" ref={root}>
      <div className="sprog" aria-hidden="true" />
      <Intro />
      <Nav />
      <main>
        <Hero />
        <Marquee />
        <BeforeAfterToggle />
        <Results />
        <Features />
        <HowItWorks />
        <Stats />
        <Faq />
        <Cta />
      </main>
      <Footer />
    </div>
  );
}
