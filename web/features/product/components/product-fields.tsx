import { Dropzone } from "@/components/ui/dropzone";
import { Field } from "@/components/ui/field";
import type { Category } from "@/lib/api-types";

/**
 * The 5 templates and the images each one always gives (product/run.py).
 * Preview: /product-templates/<value>.webp (4:5). A missing file leaves a plain glass card.
 * `show` must be literal class names: Tailwind only finds classes written out in full.
 */
const TEMPLATES: { value: Category; label: string; shots: string; upload: string; show: string }[] = [
  { value: "food", label: "Food", shots: "Colour surface with props · Top-down flat lay · Colour blocks",
    upload: "Front of the pack on a plain background", show: "group-has-[input[value=food]:checked]/product:block" },
  { value: "beauty", label: "Beauty", shots: "White plinth · Leaf-shadow backdrop · Stone with botanicals",
    upload: "Front of the bottle or jar on a plain background", show: "group-has-[input[value=beauty]:checked]/product:block" },
  { value: "fashion", label: "Clothing", shots: "Front flat lay · Back flat lay (or folded) · Fabric close-up",
    upload: "Any clear photo of the front: hanging, worn or laid down", show: "group-has-[input[value=fashion]:checked]/product:block" },
  { value: "mobile", label: "Mobile app", shots: "Phone mockup + your other screens, 3 angles",
    upload: "Full-size home screen screenshot", show: "group-has-[input[value=mobile]:checked]/product:block" },
  { value: "web", label: "Web app", shots: "Laptop mockup + your other pages, 3 angles",
    upload: "Full-size landing page screenshot", show: "group-has-[input[value=web]:checked]/product:block" },
];

const ACCEPT = ".jpg,.jpeg,.png,.webp";

export function ProductFields() {
  return (
    <div className="group/product space-y-3">
      <fieldset>
        <legend className="mb-1.5 text-xs font-medium text-white/85">Template</legend>
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-5">
          {TEMPLATES.map((t) => (
            <label key={t.value}
              className="group/card cursor-pointer rounded-2xl border border-white/10 bg-white/[0.03] p-1.5 backdrop-blur-md transition-all hover:border-white/20 has-checked:border-lime/50 has-checked:bg-lime/[0.04] has-checked:shadow-[inset_0_1px_0_0_rgba(255,255,255,0.16),0_4px_16px_rgba(0,0,0,0.35)] has-checked:ring-1 has-checked:ring-lime/30 has-[:focus-visible]:border-lime">
              <input type="radio" name="category" value={t.value} defaultChecked={t.value === "food"} className="sr-only" />
              <span aria-hidden style={{ backgroundImage: `url(/product-templates/${t.value}.webp)` }}
                className="block aspect-[4/5] rounded-xl border border-white/5 bg-white/[0.04] bg-cover bg-center" />
              <span className="mt-1.5 block text-center text-xs text-muted group-has-checked/card:font-bold group-has-checked/card:text-lime">{t.label}</span>
            </label>
          ))}
        </div>
        {TEMPLATES.map((t) => (
          <p key={t.value} className={`mt-1.5 hidden text-[11px] text-muted ${t.show}`}>You get: {t.shots}</p>
        ))}
      </fieldset>

      <Field label="Main image" hint="The AI copies it">
        <Dropzone name="file" accept={ACCEPT} label="Choose an image" image hint="JPG, PNG or WebP" />
      </Field>
      {TEMPLATES.map((t) => (
        <p key={t.value} className={`-mt-1.5 hidden text-[11px] text-muted ${t.show}`}>Tip: {t.upload}</p>
      ))}

      <div className="hidden group-has-[input[value=fashion]:checked]/product:block">
        <Field label="Back photo" hint="Optional">
          <Dropzone name="back" accept={ACCEPT} label="Choose the back view" image hint="Swaps the folded shot for a back flat lay" />
        </Field>
      </div>
      <div className="hidden group-has-[input[value=mobile]:checked]/product:block group-has-[input[value=web]:checked]/product:block">
        <Field label="More screens" hint="Optional, up to 4">
          <Dropzone name="extra" accept={ACCEPT} multiple label="Choose screenshots" hint="Each one floats beside the main device" />
        </Field>
      </div>
    </div>
  );
}
