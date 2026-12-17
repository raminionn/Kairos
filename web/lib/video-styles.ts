// Hook and caption looks of the reels. The names match render/captions.py (HOOK_STYLES, CAPTION_STYLES).
// Previews: /video-styles/hook-<value>.webp and /video-styles/caption-<value>.webp, made with the real render.

export const HOOK_STYLES = [
  { value: "dark", label: "Dark box" },
  { value: "lime", label: "Lime box" },
  { value: "bold", label: "Bold outline" },
] as const;

export const CAPTION_STYLES = [
  { value: "yellow", label: "Yellow" },
  { value: "box", label: "Box" },
  { value: "karaoke", label: "Karaoke" },
] as const;

export type HookStyle = (typeof HOOK_STYLES)[number]["value"];
export type CaptionStyle = (typeof CAPTION_STYLES)[number]["value"];
export const DEFAULT_HOOK_STYLE: HookStyle = "dark";
export const DEFAULT_CAPTION_STYLE: CaptionStyle = "yellow";
