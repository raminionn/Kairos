import Link from "next/link";
import Image from "next/image";
import {
  ArrowRight,
  Check,
  Download,
  FileText,
  Film,
  ImageIcon,
  Layers,
  Mic,
  Plus,
  ScanEye,
  ShieldCheck,
  Sparkles,
  Upload,
  Waves,
  X,
} from "lucide-react";
import { MOCKUPS, SHOWCASE } from "./showcase";


/** Pill button with an arrow in a circle that slides on hover. */
export function PillLink({ href, children, tone = "blue" }: { href: string; children: React.ReactNode; tone?: "blue" | "dark" | "light" }) {
  return (
    <Link href={href} className={`pill pill-${tone} magnetic`}>
      <span className="pill-label">{children}</span>
      <span className="pill-arrow" aria-hidden="true">
        <ArrowRight size={16} strokeWidth={2.4} />
        <ArrowRight size={16} strokeWidth={2.4} />
      </span>
    </Link>
  );
}

function Badge({ children, tone = "light" }: { children: React.ReactNode; tone?: "light" | "dark" }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

// ---------------------------------------------------------------------------

export function Intro() {
  return (
    <div className="intro" aria-hidden="true">
      <i className="ip ip-b" />
      <i className="ip ip-l" />
      <i className="ip ip-c" />
      <Image className="intro-mark" src="/brand/kairos-logo-lime.png" alt="" width={705} height={900} priority />
    </div>
  );
}

export function Nav() {
  return (
    <header className="nav">
      <div className="nav-in">
        <Link className="brand" href="/" aria-label="Kairos home">
          <Image src="/brand/kairos-mark-charcoal.png" alt="" width={422} height={480} priority />
          <span>Kairos</span>
        </Link>
        <nav className="nav-links" aria-label="Sections">
          <a href="#results">Results</a>
          <a href="#features">Features</a>
          <a href="#how">How it works</a>
          <a href="#faq">FAQ</a>
        </nav>
        <PillLink href="/video" tone="dark">Start creating</PillLink>
      </div>
    </header>
  );
}

/** A coded copy of the video workspace: steps, ranked clips and the reasons for #1. */
function AppPreview() {
  const clips = [
    { t: "Why most first rounds fail", s: "0.81", c: "g1" },
    { t: "The hiring mistake", s: "0.77", c: "g2" },
    { t: "Burn rate in a minute", s: "0.72", c: "g3" },
    { t: "Say no to your first investor", s: "0.68", c: "g4" },
  ];
  const why = [
    ["Hook", 88],
    ["Self-contained", 74],
    ["Emotional peak", 62],
    ["Pacing", 55],
  ] as const;
  return (
    <div className="app" aria-hidden="true">
      <div className="app-bar">
        <i /><i /><i />
        <span>kairos.app/video</span>
      </div>
      <div className="app-body">
        <aside className="app-side">
          <Image src="/brand/kairos-mark-lime.png" alt="" width={422} height={480} />
          <b className="on"><Film size={14} /> Video clips</b>
          <b><ImageIcon size={14} /> Product shots</b>
          <b><Layers size={14} /> Carousels</b>
          <div className="app-proj">
            <small>Projects</small>
            <p className="on">podcast_ep42.mp4<em>done</em></p>
            <p>honey_jar.jpg<em>done</em></p>
            <p>5 funding myths<em>done</em></p>
          </div>
        </aside>
        <div className="app-main">
          <div className="app-head">
            <div><small>Video clips</small><h4>podcast_ep42.mp4</h4></div>
            <span className="app-done">● done</span>
          </div>
          <div className="app-steps">
            {["Upload", "Transcript", "Pick clips", "Final videos"].map((s, i) => (
              <span key={s} className={`app-step${i < 3 ? " ok" : ""}${i === 2 ? " cur" : ""}`}>
                {i < 3 ? <Check size={11} strokeWidth={3} /> : null}{s}
              </span>
            ))}
          </div>
          <div className="app-grid">
            <div className="app-clips">
              {clips.map((c, i) => (
                <div key={c.t} className={`app-clip ${c.c}`}>
                  <span className="rank">#{i + 1}</span>
                  <p>{c.t}</p>
                  <em>{c.s}</em>
                </div>
              ))}
            </div>
            <div className="app-why">
              <small>Why #1 was picked</small>
              {why.map(([k, v]) => (
                <div key={k} className="why-row">
                  <span>{k}</span>
                  <div className="why-bar"><i style={{ "--w": `${v}%` } as React.CSSProperties} /></div>
                  <b>{(v / 100).toFixed(2)}</b>
                </div>
              ))}
              <p className="why-note">Strong question in the first 3 s, ends on a clear answer.</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function Hero() {
  return (
    <section className="hero" id="top">
      <div className="hero-sky" aria-hidden="true">
        <i className="blob b1" /><i className="blob b2" /><i className="blob b3" />
      </div>
      <div className="hero-copy">
        <h1 className="hero-title">
          <span className="w">Your</span> <span className="w">AI</span>{" "}
          <span className="hero-k">
            <Image src="/brand/kairos-mark-lime.png" alt="" width={422} height={480} priority />
          </span>{" "}
          <span className="w">Content</span> <span className="w">Studio</span>
        </h1>
        <p className="hero-sub">
          Turn long videos into ranked short clips, one product photo into studio shots, and your notes into
          LinkedIn carousels. Every pick comes with its reason.
        </p>
        <div className="hero-cta">
          <PillLink href="/video">Upload a video</PillLink>
          <PillLink href="#results" tone="light">See real results</PillLink>
        </div>
        <ul className="hero-trust">
          <li><Sparkles size={15} /> Clips ranked with reasons</li>
          <li><ShieldCheck size={15} /> Your product never altered</li>
          <li><Layers size={15} /> Three tools, one upload</li>
        </ul>
      </div>
      <div className="hero-stage">
        <div className="hero-app"><AppPreview /></div>
        <div className="float f1" aria-hidden="true"><b>#1</b> 0.81 clip score</div>
        <div className="float f2" aria-hidden="true"><Check size={14} strokeWidth={3} /> Product check passed</div>
        <div className="float f3" aria-hidden="true"><Image src="/brand/kairos-mark-blue.png" alt="" width={422} height={480} /> 12 clips found</div>
      </div>
    </section>
  );
}

export function BeforeAfterToggle() {
  return (
    <section className="toggle-sec" id="before-after">
      <h2 className="h2 split">Better content starts<br />with the right moment</h2>
      <div className="tg" data-state="before">
        <div className="tg-head">
          <span className="tg-lbl tg-lbl-b">Before Kairos</span>
          <span className="tg-knob" aria-hidden="true">
            <span className="tg-track"><span className="tg-thumb"><Image src="/brand/kairos-mark-lime.png" alt="" width={422} height={480} /></span></span>
          </span>
          <span className="tg-lbl tg-lbl-a">After Kairos</span>
        </div>
        <div className="tg-card">
          <div className="tg-pane tg-before">
            <div>
              <h3>Making content by hand today</h3>
              <ul>
                <li><X size={16} strokeWidth={3} /> Hours scrubbing a timeline to find one good moment</li>
                <li><X size={16} strokeWidth={3} /> A studio booking for every new product photo</li>
                <li><X size={16} strokeWidth={3} /> Rewriting the same idea for every platform</li>
              </ul>
            </div>
            <div className="tg-stats">
              <div><b>Hours</b><span>of editing per video</span></div>
              <div><b>Guesswork</b><span>on what to post</span></div>
            </div>
          </div>
          <div className="tg-pane tg-after">
            <div>
              <h3>A smarter way to make content</h3>
              <ul>
                <li><Check size={16} strokeWidth={3} /> Ranked clips, each with the reason it was picked</li>
                <li><Check size={16} strokeWidth={3} /> Ad-ready shots from one phone photo</li>
                <li><Check size={16} strokeWidth={3} /> A LinkedIn carousel from a video or your notes</li>
              </ul>
            </div>
            <div className="tg-stats">
              <div><b>4m 6s</b><span>for a 12 minute video</span></div>
              <div><b>3×</b><span>studio shots per photo</span></div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

/** For online sellers. Each card turns from phone photo to Kairos shot as it scrolls into view. */
export function Results() {
  if (SHOWCASE.length === 0) return null;
  const labels = ["Apparel", "Skincare", "Food"];
  return (
    <section className="uc uc-dark" id="results">
      <div className="uc-head">
        <span className="uc-tag">For online sellers</span>
        <h2 className="h2 split">No photographer.<br />No studio.</h2>
        <p className="lead">Just your phone photo. Scroll to see what Kairos made.</p>
      </div>
      <div className="bx-row">
        {SHOWCASE.map((p, i) => (
          <figure key={p.after} className="bx">
            <div className="bx-img">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={p.before} alt={`Before: ${p.title}`} />
              <div className="bx-after">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={p.after} alt={`After: ${p.title}`} />
              </div>
              <i className="bx-line" />
              <span className="bx-tag t-before">Phone photo</span>
              <span className="bx-tag t-after">Kairos</span>
            </div>
            <figcaption>{labels[i] ?? p.title}</figcaption>
          </figure>
        ))}
      </div>
    </section>
  );
}

/** For app and web makers. Two mockups rise in as you scroll. */
export function Mockups() {
  return (
    <section className="uc" id="mockups">
      <div className="uc-head">
        <span className="uc-tag">For app and web makers</span>
        <h2 className="h2 split">Screenshots in.<br />Launch visuals out.</h2>
      </div>
      <div className="mk-grid">
        {MOCKUPS.map((m) => (
          <figure key={m.src} className="mk">
            <div className="mk-img"><Image src={m.src} alt={m.title} width={1264} height={848} /></div>
            <figcaption>{m.title}</figcaption>
          </figure>
        ))}
      </div>
    </section>
  );
}

/** For creators: long video in, ranked clips out. */
export function Clips() {
  return (
    <section className="uc uc-split" id="features">
      <div className="uc-head left">
        <span className="uc-tag">For creators</span>
        <h2 className="h2 left split">One long video.<br />A week of clips.</h2>
        <p className="lead">Ranked best first, with the reason for each pick. A horizontal clip in a card with captions, the format trending on Instagram.</p>
      </div>
      <div className="clip-vis">
        <div className="cv-demo">
          <figure className="cv-src">
            <video src="/demo/gamer-source.mp4" poster="/demo/gamer-source-poster.webp" autoPlay muted loop playsInline aria-label="Original 16:9 gameplay video" />
            <span className="cv-tag">Before · 2:48 gameplay</span>
          </figure>
          <span className="cv-arrow" aria-hidden="true"><ArrowRight size={20} /></span>
          <figure className="cv-reel">
            <video src="/demo/gamer-reel.mp4" poster="/demo/gamer-reel-poster.webp" autoPlay muted loop playsInline aria-label="9:16 reel Kairos made from it" />
            <span className="cv-tag lime">After · reel</span>
          </figure>
        </div>
        <div className="why-card">
          <small>Why this clip · real output</small>
          {([["Self-contained", 5], ["Hook", 3], ["Pacing", 3]] as const).map(([k, v]) => (
            <div key={k} className="why-row"><span>{k}</span><div className="why-bar"><i style={{ "--w": `${v * 10}%` } as React.CSSProperties} /></div><b>{v.toFixed(1)}</b></div>
          ))}
          <p className="why-note">Plain reasons, like: &ldquo;Ends with a like and subscribe outro instead of right after the payoff.&rdquo;</p>
        </div>
        <p className="cv-who">Live pilot · <b>The Casual Gamer</b> · 1.1M views · 657 videos</p>
      </div>
    </section>
  );
}

/** For LinkedIn: notes in, carousel out. Slides drift sideways as you scroll. */
export function Carousels() {
  return (
    <section className="uc uc-car" id="carousels">
      <div className="uc-head">
        <span className="uc-tag">For LinkedIn</span>
        <h2 className="h2 split">Your notes,<br />as a carousel.</h2>
      </div>
      <div className="car-track" aria-hidden="true">
        {["bold", "editorial", "midnight", "notebook", "bold", "editorial"].map((n, i) => (
          <Image key={n + i} src={`/carousel-themes/${n}.webp`} alt="" width={720} height={900} />
        ))}
      </div>
    </section>
  );
}

export function HowItWorks() {
  const steps = [
    { n: "01", t: "Upload", d: "Drop in a long video, a product photo or your notes." },
    { n: "02", t: "Kairos thinks", d: "It reads every word and shot, then scores each moment." },
    { n: "03", t: "Post", d: "Download ranked clips, studio shots or a carousel PDF." },
  ];
  return (
    <section className="how" id="how">
      <div className="how-copy">
        <Badge>How it works</Badge>
        <h2 className="h2 left split">From upload<br />to post in minutes</h2>
        <p className="lead">Upload once. Kairos does the slow part and shows you why it chose every result.</p>
        <ol className="how-list">
          {steps.map((s, i) => (
            <li key={s.n} className={`how-item${i === 0 ? " on" : ""}`} data-i={i}>
              <button type="button"><span>{s.n}</span><div><b>{s.t}</b><p>{s.d}</p></div></button>
              <i className="how-prog" />
            </li>
          ))}
        </ol>
      </div>
      <div className="how-vis" aria-hidden="true">
        <div className="how-pills">{steps.map((s, i) => <span key={s.n} className={i === 0 ? "on" : ""}>Step {s.n}</span>)}</div>
        <div className="how-scene sc-0 on">
          <div className="drop"><Upload size={34} /><b>podcast_ep42.mp4</b><div className="drop-bar"><i /></div><small>Uploading 1.2 GB</small></div>
        </div>
        <div className="how-scene sc-1">
          <div className="orbit">
            <div className="core"><Image src="/brand/kairos-mark-lime.png" alt="" width={422} height={480} /></div>
            <span className="node n1"><FileText size={20} /></span>
            <span className="node n2"><ScanEye size={20} /></span>
            <span className="node n3"><Waves size={20} /></span>
            <span className="node n4"><Mic size={20} /></span>
            <svg className="links" viewBox="0 0 400 300"><path d="M200 150 L80 70 M200 150 L320 70 M200 150 L80 230 M200 150 L320 230" /></svg>
          </div>
          <b className="scene-cap">Reading transcript, scenes and audio</b>
        </div>
        <div className="how-scene sc-2">
          <div className="outs">
            {["#1 · 0:44", "#2 · 0:38", "#3 · 0:51"].map((t, i) => (
              <div key={t} className={`out o${i}`}><span>{t}</span><Download size={16} /></div>
            ))}
          </div>
          <b className="scene-cap">Ready to post, 1080×1920</b>
        </div>
      </div>
    </section>
  );
}

export function Stats() {
  return (
    <section className="stats" id="stats">
      <div className="sec-head center">
        <Badge>Built and tested</Badge>
        <h2 className="h2 split">Real numbers from<br />our own test runs</h2>
        <p className="lead">Measured on our own test runs, not guessed.</p>
      </div>
      <div className="stat-grid">
        <div className="st st-light"><small>Automated tests passed</small><b><span className="count" data-to="281">0</span>/281</b><p>Every requirement marked done has a test.</p></div>
        <div className="st st-dark"><small>12 minute video to ranked clips</small><b>4m <span className="count" data-to="6">0</span>s</b><p>Target was 10 minutes.</p></div>
        <div className="st st-blue"><small>Studio shots from one photo</small><b><span className="count" data-to="3">0</span>×</b><p>Made at the same time, in parallel.</p></div>
      </div>
    </section>
  );
}

export function Faq() {
  const qs = [
    ["Which videos work best with Kairos?", "Podcasts, lectures, interviews, vlogs and gaming videos. Kairos detects the genre and scores clips with weights made for that genre."],
    ["How does Kairos decide which clip is the best?", "A model scores each candidate on hook, self-containment, emotional peak, pacing, retention risk and genre fit. Code combines the scores and ranks them, and every clip shows its reasons."],
    ["Will generated product photos change my product?", "No. Every image is checked against your original photo. If a check fails, Kairos puts your real product back or makes the image again."],
    ["Can I turn a video into a LinkedIn carousel?", "Yes. Pick a finished video job as the source, and Kairos plans the slides from its transcript."],
    ["What files can I upload?", "MP4, MOV, MKV or WebM for video, and JPG, PNG or WebP for product photos."],
  ];
  return (
    <section className="faq" id="faq">
      <div className="faq-side">
        <h2 className="h2 left split">Frequently<br />asked questions</h2>
        <p className="lead">Quick answers about clips, product shots and carousels.</p>
        <div className="ask">
          <Image src="/brand/kairos-mark-lime.png" alt="" width={422} height={480} />
          <b>Still have questions?</b>
          <p>Try it on your own video. It takes a few minutes.</p>
          <PillLink href="/video" tone="dark">Try it now</PillLink>
        </div>
      </div>
      <div className="faq-list">
        {qs.map(([q, a], i) => (
          <details key={q} open={i === 0}>
            <summary>{q}<span className="pm"><Plus size={18} /></span></summary>
            <div className="ans"><p>{a}</p></div>
          </details>
        ))}
      </div>
    </section>
  );
}

export function Cta() {
  return (
    <section className="cta" id="contact">
      <div className="cta-bg" aria-hidden="true">
        <Image className="cta-k k1" src="/brand/kairos-mark-lime.png" alt="" width={422} height={480} />
      </div>
      <h2 className="h2 split">Ready to create<br />smarter?</h2>
      <p className="lead">Upload one long video and get a week of content back, with the reasons behind every pick.</p>
      <div className="hero-cta">
        <PillLink href="/video" tone="light">Upload a video</PillLink>
        <PillLink href="/product" tone="dark">Try product photos</PillLink>
      </div>
    </section>
  );
}

export function Footer() {
  return (
    <footer className="foot">
      <div className="foot-card">
        <a className="brand" href="#top" aria-label="Kairos, back to top">
          <Image src="/brand/kairos-mark-charcoal.png" alt="" width={422} height={480} />
          <span>Kairos</span>
        </a>
        <nav className="foot-links" aria-label="Footer">
          <Link href="/video">Video clips</Link>
          <Link href="/product">Product shots</Link>
          <Link href="/carousel">Carousels</Link>
          <a href="#faq">FAQ</a>
        </nav>
        <span className="foot-copy">© 2026 Kairos Creative Studio</span>
      </div>
    </footer>
  );
}

/** The 60 second product film. */
export function FilmSection() {
  return (
    <section className="film" id="film">
      <div className="sec-head center">
        <Badge>60 second film</Badge>
        <h2 className="h2 split">See Kairos<br />in a minute</h2>
      </div>
      <div className="film-frame">
        <video src="/demo/kairos-pitch.mp4" poster="/demo/kairos-pitch-poster.webp" controls muted playsInline preload="metadata" />
      </div>
    </section>
  );
}

const PILOTS = [
  { name: "footballmerchandise.pk", role: "Football kits store, Pakistan", uses: "Product shots", logo: "/pilots/fmpk-logo.jpg", out: "/pilots/fmpk-out1.webp" },
  { name: "Q3DP · quick3dp.com", role: "3D printing studio at NSTP", uses: "Carousels + mockups", logo: "/pilots/q3dp-logo.png", out: "/pilots/q3dp-out.webp", pos: "0 0" },
  { name: "Humza Malik", role: "Short Form Creator @ Raw Theory · 3K+ followers", uses: "LinkedIn carousels", logo: "/pilots/humza.png", out: "/carousel-themes/bold.webp" },
  { name: "The Casual Gamer", role: "YouTube · 1.1M views · 657 videos", uses: "Long video to reels", logo: "", out: "/demo/gamer-source-poster.webp" },
];

/** Real people and brands already using Kairos. */
export function Pilots() {
  return (
    <section className="pilots" id="pilots">
      <div className="sec-head center">
        <Badge>Live pilots</Badge>
        <h2 className="h2 split">Already running.<br />With real brands.</h2>
        <p className="lead">A store, a 3D print studio, a LinkedIn creator and a gaming channel use Kairos every week.</p>
      </div>
      <div className="pl-grid">
        {PILOTS.map((p) => (
          <article key={p.name} className="pl">
            <div className="pl-out">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={p.out} alt={`Made with Kairos for ${p.name}`} style={p.pos ? { objectPosition: p.pos } : undefined} />
              <span>Made with Kairos</span>
            </div>
            {p.logo ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img className="pl-av" src={p.logo} alt="" />
            ) : (
              <span className="pl-av pl-play" aria-hidden="true"><Film size={26} /></span>
            )}
            <h3>{p.name}</h3>
            <p>{p.role}</p>
            <em>{p.uses}</em>
          </article>
        ))}
      </div>
    </section>
  );
}
