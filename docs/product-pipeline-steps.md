# Product pipeline: output of each step

What every step of `python -m product` makes, and the file `--debug` saves for it.
Run it with:

```
python -m product data/debug/rm/request.json data/debug/rm/result.json --debug
```

Step files go to `debug/` next to `result.json`. The final shots go to `variants/`.
Example pictures for each step go in `docs/images/pipeline/` (same file names).

## Clothing (fashion)

Up to 2 photos (front and back). Each photo goes through steps 1 to 5, then 6 and 7 run once.

| # | Step | What it does | Debug file | What to look for |
|---|------|--------------|------------|------------------|
| 1 | Source | The uploaded photo, as is. | `photo0_1_source.png` | The garment is in view and in focus. |
| 2 | Raw mask | BiRefNet finds the main object. Outside the mask is dimmed, the green line is the mask edge. | `photo0_2_mask_raw.png` | Hand, hanger or clutter included by mistake. |
| 3 | Clean mask | `gate.clean_mask` removes thin parts (hanger hook, fingers), keeps the biggest piece and fills holes. Red = removed in this step. | `photo0_3_mask_clean.png` | Red only on things that are not the garment. |
| 4 | Cutout | The garment cut out on white and cropped. This is the only image the AI gets. | `photo0_4_cutout.png` | Nothing but the garment. |
| 5 | Print text | OCR reads all text on the cutout. Green box = real print, used. Red box = ignored (too small, low score, or near the edge like hanger tags). | `photo0_5_text.png` and `.txt` | Sponsor or logo text is green, tag text is red. |
| 6 | AI request | The prompt and reference images sent for each shot. | `v1-a0_prompt.txt`, `v1-a0_ref1.png` | The prompt says "The print reads exactly ..." with the right words. |
| 7 | Shots | v1 front flat lay, v2 back (or folded if one photo), v3 close-up of the print side. | `variants/v1.png` ... `v3.png` | Same colours, logo and print. No hanger, hand or extra text. |

## Food and beauty (product)

| # | Step | What it does | Debug file |
|---|------|--------------|------------|
| 1 | Source | The uploaded photo. | `1_source.png` |
| 2 | Mask | BiRefNet finds the product. | `2_mask.png` |
| 3 | Cutout | The product on white. | `3_cutout.png` |
| 4 | AI request | Prompt plus 2 refs: the photo and the cutout. | `v1-a0_prompt.txt`, `v1-a0_ref1.png`, `v1-a0_ref2.png` |
| 5 | Shots | 2 shots. | `variants/v1.png`, `v2.png` |

## App (mobile and web)

No mask or OCR. The screenshots are placed on a layout sheet, then sent with the screenshots.

| # | Step | What it does | Debug file |
|---|------|--------------|------------|
| 1 | AI request | Layout sheet (ref1) plus each screenshot. | `v1-a0_prompt.txt`, `v1-a0_ref1.png` ... |
| 2 | Shots | 3 shots. | `variants/v1.png` ... `v3.png` |

## Example: Real Madrid jersey

Photo held by a hand on a wooden hanger, with clutter on both sides.

<!-- Add the files from data/debug/rm/debug/ to docs/images/pipeline/rm/ -->

| Step | Output |
|------|--------|
| 1 Source | ![](images/pipeline/rm/photo0_1_source.png) |
| 2 Raw mask | ![](images/pipeline/rm/photo0_2_mask_raw.png) |
| 3 Clean mask | ![](images/pipeline/rm/photo0_3_mask_clean.png) |
| 4 Cutout | ![](images/pipeline/rm/photo0_4_cutout.png) |
| 5 Print text | ![](images/pipeline/rm/photo0_5_text.png) |
| 7 Front shot | ![](images/pipeline/rm/v1.png) |
| 7 Close-up | ![](images/pipeline/rm/v3.png) |
