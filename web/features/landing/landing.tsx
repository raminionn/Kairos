"use client";

import { useEffect, useRef } from "react";
import { Geist, Geist_Mono } from "next/font/google";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { BeforeAfterToggle, Carousels, Clips, Cta, Faq, Footer, Hero, HowItWorks, Intro, Mockups, Nav, Results, Stats } from "./sections";
import "./landing.css";

gsap.registerPlugin(ScrollTrigger);

// Geist for headings and text, Geist Mono for small labels and numbers.
const geist = Geist({ subsets: ["latin"], variable: "--font-geist" });
const geistMono = Geist_Mono({ subsets: ["latin"], variable: "--font-geist-mono" });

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

    // ---- Before/after toggle: flips by itself as you scroll past it. ------
    const tg = $(".tg");
    const setTg = (st: "before" | "after") => {
      if (tg && tg.dataset.state !== st) tg.dataset.state = st;
    };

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
        .from(".app .why-bar i", { scaleX: 0, stagger: 0.08, duration: 1, ease: "power3.out" }, "<")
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

      // Toggle: pin briefly and flip to "after" halfway through.
      gsap.from(".tg", { y: 80, opacity: 0, scale: 0.96, duration: 1.2, ease: "power4.out", scrollTrigger: { trigger: ".tg", start: "top 85%" } });
      ScrollTrigger.create({ trigger: ".toggle-sec", start: "top top", end: "+=70%", pin: true, onUpdate: (st) => setTg(st.progress > 0.45 ? "after" : "before") });

      // Real results: pin, then each product wipes from before to after.
      const slides = $$(".rs-slide");
      const texts = $$(".rs-text");
      const dots = $$(".rs-dots b");
      if (slides.length) {
        gsap.set(slides, { "--pos": "100%" });
        gsap.set(slides.slice(1), { autoAlpha: 0 });
        gsap.set(texts.slice(1), { autoAlpha: 0, y: 30 });
        gsap.set(dots, { scaleX: 0 });
        const tl = gsap.timeline({ defaults: { ease: "none" }, scrollTrigger: { trigger: ".rs", start: "center center", end: `+=${slides.length * 110}%`, pin: true, scrub: 0.6 } });
        slides.forEach((sl, k) => {
          tl.to(sl, { "--pos": "0%", duration: 1, ease: "power1.inOut" }, k === 0 ? 0.15 : ">");
          tl.to(dots[k], { scaleX: 1, duration: 1 }, "<");
          tl.to({}, { duration: 0.35 });
          if (k < slides.length - 1) {
            tl.to(sl, { autoAlpha: 0, scale: 0.96, duration: 0.4 });
            tl.fromTo(slides[k + 1], { autoAlpha: 0, scale: 1.04 }, { autoAlpha: 1, scale: 1, duration: 0.4 }, "<");
            tl.to(texts[k], { autoAlpha: 0, y: -30, duration: 0.3 }, "<");
            tl.to(texts[k + 1], { autoAlpha: 1, y: 0, duration: 0.3 }, ">-0.05");
          }
        });
      }

      // Mockups: frame grows in, then the website wipes up over the app.
      const mks = $$(".mk-slide");
      if (mks.length > 1) {
        gsap.set(mks.slice(1), { clipPath: "inset(100% 0% 0% 0%)" });
        const ml = gsap.timeline({ defaults: { ease: "none" }, scrollTrigger: { trigger: ".mk-wrap", start: "center center", end: `+=${(mks.length - 1) * 120 + 40}%`, pin: true, scrub: 0.6 } });
        ml.to({}, { duration: 0.3 });
        mks.slice(1).forEach((m, k) => {
          ml.to(m, { clipPath: "inset(0% 0% 0% 0%)", duration: 1, ease: "power2.inOut" });
          ml.fromTo(m.querySelector("img"), { scale: 1.2 }, { scale: 1, duration: 1, ease: "power2.out" }, "<");
          ml.to(mks[k].querySelector("img"), { scale: 0.92, opacity: 0.4, duration: 1 }, "<");
          ml.to({}, { duration: 0.3 });
        });
      }
      gsap.fromTo(".mk-frame", { scale: 0.86, borderRadius: 60 }, { scale: 1, borderRadius: 28, ease: "none", scrollTrigger: { trigger: ".mk-wrap", start: "top bottom", end: "center center", scrub: true } });

      // Use-case chapters.
      $$(".cmp > div, .uc-chips li, .uc-list li").forEach((n, k) =>
        gsap.from(n, { y: 30, opacity: 0, duration: 0.8, delay: (k % 4) * 0.06, ease: "power3.out", scrollTrigger: { trigger: n, start: "top 90%" } }),
      );
      gsap.from(".cv-card", { y: 80, opacity: 0, stagger: 0.12, duration: 1.1, ease: "power4.out", scrollTrigger: { trigger: ".clip-vis", start: "top 80%" } });
      gsap.from(".why-card", { y: 40, opacity: 0, duration: 1, ease: "power3.out", scrollTrigger: { trigger: ".clip-vis", start: "top 70%" } });
      gsap.from(".why-card .why-bar i", { scaleX: 0, stagger: 0.1, duration: 1.1, ease: "power3.out", scrollTrigger: { trigger: ".why-card", start: "top 85%" } });
      gsap.fromTo(".car-track", { xPercent: 8 }, { xPercent: -28, ease: "none", scrollTrigger: { trigger: ".uc-car", start: "top bottom", end: "bottom top", scrub: 0.5 } });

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
      setTg("after");
      $$(".rs, .mk-frame").forEach((n) => n.classList.add("static"));
      goStep(0, false);
      $$(".count").forEach((c) => { c.textContent = c.dataset.to ?? ""; });
    });

    return () => {
      off.forEach((f) => f());
      stepTween?.kill();
      mm.revert();
    };
  }, []);

  return (
    <div className={`ld ${geist.variable} ${geistMono.variable}`} ref={root}>
      <div className="sprog" aria-hidden="true" />
      <Intro />
      <Nav />
      <main>
        <Hero />
        <BeforeAfterToggle />
        <Results />
        <Mockups />
        <Clips />
        <Carousels />
        <HowItWorks />
        <Stats />
        <Faq />
        <Cta />
      </main>
      <Footer />
    </div>
  );
}
