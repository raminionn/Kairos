import Image from "next/image";
import Link from "next/link";
import { Clapperboard, GalleryHorizontalEnd, Package, type LucideIcon } from "lucide-react";
import type { Job, JobKind } from "@/lib/api-types";

/** Features only: each feature page holds its own projects. */
const ITEMS: { key: JobKind; label: string; href: string; Icon: LucideIcon }[] = [
  { key: "video", label: "Video clips", href: "/video", Icon: Clapperboard },
  { key: "product", label: "Product shots", href: "/product", Icon: Package },
  { key: "carousel", label: "Carousels", href: "/carousel", Icon: GalleryHorizontalEnd },
];

/** Top studio navigation bar with the Kairos mark. */
export function Rail({ active, all = [] }: { active: JobKind | "jobs"; all?: Job[] }) {
  const running = (k: string) => all.some((j) => j.kind === k && (j.status === "queued" || j.status === "running"));
  return (
    <header
      aria-label="Modules"
      className="sticky top-0 z-40 flex h-14 w-full shrink-0 items-center justify-between border-b border-line bg-[#0c0d12]/95 px-4 backdrop-blur-md md:h-16 md:px-8"
    >
      <div className="flex items-center gap-6 md:gap-8">
        <Link
          href="/"
          aria-label="Kairos home"
          className="flex items-center gap-2.5 transition-transform duration-200 hover:scale-[1.03]"
        >
          <span className="grid size-9 place-items-center rounded-xl bg-charcoal ring-1 ring-white/10">
            <Image src="/brand/kairos-mark-lime.png" alt="" width={422} height={480} className="h-5 w-auto" priority />
          </span>
          <span className="hidden text-[17px] font-semibold tracking-tight text-white md:inline">Kairos</span>
        </Link>
        <nav className="flex items-center gap-1 overflow-x-auto py-1 text-sm md:gap-1.5">
          {ITEMS.map(({ key, label, href, Icon }) => {
            const on = key === active;
            return (
              <Link
                key={key}
                href={href}
                aria-current={on ? "page" : undefined}
                aria-label={label}
                title={label}
                className={`relative flex items-center gap-2 rounded-xl px-3 py-1.5 font-medium transition-all duration-150 focus-visible:ring-2 focus-visible:ring-lime focus-visible:outline-none whitespace-nowrap ${
                  on
                    ? "bg-[#1c1d27] text-white border border-[#2e3142] shadow-xs"
                    : "text-muted hover:bg-[#151620] hover:text-white"
                }`}
              >
                <Icon className={`size-4 shrink-0 ${on ? "text-lime" : ""}`} strokeWidth={1.75} aria-hidden />
                <span className="hidden sm:inline">{label}</span>
                {running(key) && (
                  <span
                    className="size-2 animate-pulse rounded-full bg-blue2 ring-2 ring-[#0c0d12]"
                    aria-label="running"
                  />
                )}
              </Link>
            );
          })}
        </nav>
      </div>

    </header>
  );
}
