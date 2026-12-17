import { Dropzone } from "@/components/ui/dropzone";
import { Field } from "@/components/ui/field";
import { CAPTION_STYLES, DEFAULT_CAPTION_STYLE, DEFAULT_HOOK_STYLE, HOOK_STYLES } from "@/lib/video-styles";

const CARD =
  "group/card cursor-pointer rounded-2xl border border-white/10 bg-white/[0.03] p-1.5 backdrop-blur-md transition-all hover:border-white/20 has-checked:border-lime/50 has-checked:bg-lime/[0.04] has-checked:shadow-[inset_0_1px_0_0_rgba(255,255,255,0.16),0_4px_16px_rgba(0,0,0,0.35)] has-checked:ring-1 has-checked:ring-lime/30 has-[:focus-visible]:border-lime";

function StylePicker({ name, legend, hint, styles, preview, initial }: {
  name: string; legend: string; hint: string; initial: string;
  styles: readonly { value: string; label: string }[]; preview: (value: string) => string;
}) {
  return (
    <fieldset>
      <legend className="mb-1.5 flex w-full items-baseline justify-between text-xs font-medium text-white/85">
        {legend}<span className="text-[11px] font-normal text-muted">{hint}</span>
      </legend>
      <div className="grid grid-cols-3 gap-2">
        {styles.map((s) => (
          <label key={s.value} className={CARD}>
            <input type="radio" name={name} value={s.value} defaultChecked={s.value === initial} className="sr-only" />
            {/* Frames from the real render, so the reel looks exactly like this. */}
            <span aria-hidden style={{ backgroundImage: `url(${preview(s.value)})` }}
              className="block aspect-[27/11] rounded-xl border border-white/5 bg-white/[0.04] bg-cover bg-center" />
            <span className="mt-1.5 block text-center text-xs text-muted group-has-checked/card:font-bold group-has-checked/card:text-lime">{s.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function VideoFields() {
  return (
    <div className="space-y-3">
      <Field label="Video">
        <Dropzone name="file" accept=".mp4,.mov,.mkv,.webm" label="Choose a long video" hint="MP4, MOV, MKV or WebM" />
      </Field>
      <StylePicker name="hook_style" legend="Hook style" hint="Top of every clip" styles={HOOK_STYLES}
        initial={DEFAULT_HOOK_STYLE} preview={(v) => `/video-styles/hook-${v}.webp`} />
      <StylePicker name="caption_style" legend="Caption style" hint="Spoken words, bottom of the clip" styles={CAPTION_STYLES}
        initial={DEFAULT_CAPTION_STYLE} preview={(v) => `/video-styles/caption-${v}.webp`} />
    </div>
  );
}
