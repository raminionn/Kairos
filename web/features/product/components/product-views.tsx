/* eslint-disable @next/next/no-img-element -- media come from the API, not from /public */
import { Download, ImageOff, RefreshCw } from "lucide-react";
import type { Output } from "@/lib/api-types";
import { fileUrl } from "@/features/jobs/api";

type ProductOutput = Extract<Output, { kind: "product_image" }>;

export function ProductTile({ output }: { output: ProductOutput }) {
  const { url } = output;
  if (!url) {
    return (
      <div className="relative grid aspect-[4/5] place-items-center rounded-2xl border border-line bg-[#161720] p-4 text-center text-xs text-muted shadow-xs">
        <span>
          <ImageOff className="mx-auto mb-2.5 size-7 text-muted" strokeWidth={1.5} aria-hidden />
          <b className="block text-sm font-semibold text-white">Generation failed</b>
          <span className="mt-1 block text-muted">The image model gave no image. Try again.</span>
        </span>
      </div>
    );
  }
  return (
    <div className="group relative aspect-[4/5] overflow-hidden rounded-2xl border border-line bg-[#12131a] shadow-xs transition-all duration-300 hover:border-lime/40 hover:shadow-lg hover:-translate-y-0.5">
      <img src={fileUrl(url)} alt="Generated product image"
        className="size-full object-cover transition-transform duration-300 group-hover:scale-105" />
    </div>
  );
}

export function ProductDrawer({ output }: { output: ProductOutput }) {
  const { url } = output;
  return (
    <div className="space-y-4">
      <ProductTile output={output} />
      <div className="flex gap-2.5 pt-2">
        <button type="button" disabled title="Coming when the API supports it"
          className="flex flex-1 cursor-not-allowed items-center justify-center gap-1.5 rounded-xl border border-line bg-[#13141d] px-3 py-2.5 text-xs font-semibold text-muted/60">
          <RefreshCw className="size-3.5" aria-hidden />
          Regenerate
        </button>
        {url ? (
          <a href={fileUrl(url)} download
            className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-lime px-3 py-2.5 text-xs font-extrabold text-black shadow-xs transition-colors hover:bg-lime/90">
            <Download className="size-3.5" aria-hidden />
            Download
          </a>
        ) : (
          <span className="flex-1 rounded-xl border border-line bg-[#13141d] px-3 py-2.5 text-center text-xs text-muted">No file</span>
        )}
      </div>
    </div>
  );
}
