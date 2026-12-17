<div align="center">

# Kairos

**Raw material in. Content ready for every platform out.**

One app that turns a long video into ranked short clips, a phone photo into product shots, and rough notes into a LinkedIn carousel.

![Python](https://img.shields.io/badge/python-3.12-blue)
![Next.js](https://img.shields.io/badge/web-Next.js%2016-black)
![Pydantic](https://img.shields.io/badge/contracts-pydantic%20v2-blueviolet)
![Whisper](https://img.shields.io/badge/speech-faster--whisper-green)
![FFmpeg](https://img.shields.io/badge/video-FFmpeg-orange)
![Status](https://img.shields.io/badge/status-in%20development-yellow)

[What it makes](#what-it-makes) | [How it works](#how-it-works) | [Status](#status) | [Quick start](#quick-start) | [Modules](#run-one-module) | [Contracts](#contracts) | [Team](#team)

<img src="docs/images/landing.webp" alt="Kairos home page: Your AI Content Studio, with the buttons Upload a video and See real results" width="820">

</div>

## Why

A content agency gets the same things from every client each week: a long recording, some product photos and a page of notes. Each platform needs a different format, so one person cuts, crops, designs and writes all day, usually in several tools. Creators and small sellers do the same work alone.

Kairos puts that work in one place. It also shows **why** it picked a clip: every clip has rubric scores and written reasons, and the total score is calculated in code, not by the language model.

Kairos makes the posts. You check them, download them and publish them yourself.

## What it makes

| You give | You get |
|---|---|
| A long video (MP4, MOV, MKV or WebM) | Up to 10 ranked vertical clips (1080 x 1920) with captions and a hook, each with a title, a caption, scores and reasons |
| One product photo or app screenshot | Two or three styled images: food, beauty, clothing, mobile app or web app |
| A topic with key points, or rough notes | A carousel as one PDF and one PNG per slide (1080 x 1350) |

### Video clips

You pick a hook style and a caption style before you start. Every clip gets the hook at the top and the spoken words at the bottom.

<img src="docs/images/reel-styles.webp" alt="Three reels of a football shirt: dark hook with yellow captions, lime hook with boxed captions, bold hook with karaoke captions" width="820">

<details>
<summary>The video form and the ranked clips in the app</summary>
<br>
<img src="docs/images/app-video-form.webp" alt="New video project form with the hook style and caption style pickers" width="820">
<br><br>
<img src="docs/images/app-clips.webp" alt="Ranked clips of a finished video project, each with a title, a length and a score" width="820">
</details>

### Product shot styles

| Beauty | Clothing | Food | Mobile app | Web app |
|:---:|:---:|:---:|:---:|:---:|
| <img src="web/public/product-templates/beauty.webp" alt="Beauty style: a serum bottle on a teal set" width="150"> | <img src="web/public/product-templates/fashion.webp" alt="Clothing style: a striped shirt on a plain background" width="150"> | <img src="web/public/product-templates/food.webp" alt="Food style: a candy pack on a purple set" width="150"> | <img src="web/public/product-templates/mobile.webp" alt="Mobile app style: three phones on a dark stand" width="150"> | <img src="web/public/product-templates/web.webp" alt="Web app style: a laptop on a stone ledge" width="150"> |

<details>
<summary>The product form in the app</summary>
<br>
<img src="docs/images/app-product-form.webp" alt="New product shoot form with the five templates" width="820">
</details>

### Example: a football shirt, front and back

Kairos removes the background, reads the real print and makes studio shots from two phone photos.

<img src="docs/images/fashion-pipeline.webp" alt="Animation of the clothing pipeline: two phone photos of a green football shirt become clean front, back and close-up studio shots" width="820">

[Watch the full video (MP4)](docs/media/fashion-pipeline.mp4)

<img src="docs/images/fashion-result.webp" alt="Result: front flat lay, back flat lay and a close-up of the print" width="820">

### Carousel themes

| Editorial | Midnight | Notebook | Bold |
|:---:|:---:|:---:|:---:|
| <img src="web/public/carousel-themes/editorial.webp" alt="Editorial carousel theme" width="180"> | <img src="web/public/carousel-themes/midnight.webp" alt="Midnight carousel theme" width="180"> | <img src="web/public/carousel-themes/notebook.webp" alt="Notebook carousel theme" width="180"> | <img src="web/public/carousel-themes/bold.webp" alt="Bold carousel theme" width="180"> |

<details>
<summary>The carousel form in the app</summary>
<br>
<img src="docs/images/carousel-form.webp" alt="Step 1 of the carousel form, where the user picks a design theme" width="820">
</details>

## How it works

```mermaid
flowchart LR
    V[Long video] --> U[Understanding]
    U -->|understanding.json| D[Decision]
    D -->|clips.json| R[Render]
    R --> C[Vertical clips with captions and hook]
    P[Product photo] --> PR[Product]
    PR --> I[Two or three images]
    N[Topic or notes] --> CA[Carousel]
    CA --> S[PDF and PNG slides]
```

The modules talk to each other only through JSON files with a fixed format, so each person can build and test a module alone.

**Understanding** transcribes the speech with a time for every word. A router then measures how much clear speech there is and chooses what to use:

| Route | When | What is used |
|---|---|---|
| transcript | enough clear speech | the transcript |
| vision | little or no speech | frame descriptions from a vision model |
| both | partial speech | transcript and frame descriptions merged |

It labels the genre and finds the shot boundaries (FFmpeg scene detection).

**Decision** reads the transcript in windows, proposes clips and moves each start and end to a sentence edge. It scores every clip on hook, self-containment, emotional peak, pacing, retention risk and genre fit. It removes duplicates, then compares the best clips in pairs, in both orders, to set the final rank.

**Render** cuts each clip to 1080 x 1920. A vertical video fills the frame, and a wide video sits whole as a rounded card on a background. It burns in the captions from the word times and the hook text in the chosen styles, and saves a thumbnail. A clip that fails does not stop the others.

**Product** sends the photo to an image model as a reference, with an instruction to keep the product unchanged. For clothing it also reads the printed text with OCR.

**Carousel** measures every slide before export. If text does not fit, it makes the text smaller in steps. If a problem remains, it exports nothing.

## Status

Updated 17 December 2026.

| Part | Status |
|---|---|
| Ingest, speech to text and router | Done. Router limits still need tuning on more videos |
| Clip selection, scoring and ranking | Done. Not yet measured against human ratings |
| Product shots | Done. Automatic check of the result is planned |
| Carousels | Done. Carousel from a processed video is planned |
| Web app with local runner | Done. Jobs are lost when the server restarts |
| Vision route, genre label and shot boundaries | Done. Uses gemini-2.5-flash-lite through OpenRouter, with a cache |
| Render: vertical frame, captions, hook, thumbnails | Done. Three hook and three caption styles, picked in the app. Tracking of the speaker is planned |
| API for video jobs (FastAPI) | Done. Jobs are kept in memory |
| Shared job queue and database | Planned |

## Quick start

Commands are for Windows PowerShell.

### See the app in two minutes

You need [Node.js](https://nodejs.org) only. The app starts with sample data and needs no key. The sample videos have text and scores but no moving picture.

```powershell
git clone https://github.com/raminionn/Kairos.git
cd Kairos\web
npm install
npm run dev
```

Open http://localhost:3000.

### Run it on your own files

You also need [uv](https://docs.astral.sh/uv/), FFmpeg (`ffmpeg` and `ffprobe` on your PATH) and an [OpenRouter](https://openrouter.ai) key.

1. From the repo root, install the Python parts. uv gets Python 3.12 for you.

   ```powershell
   uv sync --extra product
   uv pip install -r requirements.txt -r carousel/requirements.txt
   .\.venv\Scripts\Activate.ps1
   python -m playwright install chromium
   copy .env.example .env
   ```

   Food, beauty and clothing shots cut the product out of the photo with a local model. For them, use `uv sync --extra product --extra gpu` as the first line. It downloads PyTorch, which is several GB.

2. Put your key in `.env` as `OPENROUTER_API_KEY`. The other keys in that file are not used now.

3. Create `web/.env.local` with this text:

   ```ini
   KAIROS_LOCAL=1
   KAIROS_ASR_MODEL=base
   ```

4. Start the app again with `npm run dev` in `web`.

The first video downloads the Whisper model one time. Transcript text and product images go to the AI provider through OpenRouter, so do not upload private material.

## Run one module

Run these from the repo root with the virtual environment active.

```powershell
# video to understanding.json and media.json, in data/work/my_video/
python -m understanding.run data/videos/my_video.mp4

# understanding.json to ranked clips
python -m decision data/work/my_video/understanding.json clips.json

# clips.json to vertical clips with captions and hook, in out/clips/
python -m render clips.json out --source data/videos/my_video.mp4 --hook-style lime --caption-style karaoke

# API for video jobs, on http://localhost:8000
uvicorn api.app:app

# product photo to two or three images
python -m product request.json result.json

# brief to carousel
cd carousel
python -m kairos_carousel --brief examples/brief_northfield.json --out out
```

`fixtures/product.request.json` shows the product request format. [carousel/README.md](carousel/README.md) has the full carousel guide.

### Costs and safety

- Check the cost first with `--dry-run`. It runs ingest, speech to text and the router, then prints the planned vision and genre calls with an estimated price, and makes no API call.
- Cap the number of frames sent to the vision model with `KAIROS_VISION_MAX_FRAMES` (default 120), for example `$env:KAIROS_VISION_MAX_FRAMES = "5"`.
- Each API call is tried at most 3 times (2 retries with a short wait).
- Every paid result is cached on disk: `data/cache/vision/` per frame and `data/cache/genre/` per prompt. A second run of the same video costs nothing.
- After each run an `api` line shows the number of calls and tokens used.
- If the genre call fails, genre is `unknown` with a warning. If vision fails on the both route, the output uses the transcript only with a warning. If vision fails on the vision route, the run stops with an error and exit code 1.
- The key is only read from `.env` and is never printed. Tests never call the API.
- Shot detection runs locally and costs nothing. If it fails, `shots` is empty with a warning, and the rest of the run continues.

### Tests

The tests use no API key and make no paid calls.

```powershell
python -m pytest -q --ignore=carousel    # from the repo root
cd carousel; python -m pytest -q         # carousel has its own folder
cd ..\web; npx vitest run                # web app
```

## Contracts

| File | What it holds | Written by |
|---|---|---|
| `media.json` | Size, duration, frame rate, rotation and the extracted audio file | Understanding |
| `understanding.json` | Transcript, route, genre, segments and shots | Understanding |
| `clips.json` | Ranked clips with times, scores, reasons and text | Decision |
| `product.request.json`, `product.result.json` | Category, photos and the images made from them | Web app, Product |

Rules for every file:

- Paths are relative to the repo root and use forward slashes.
- Unknown fields are rejected, so a typo fails loudly.
- `genre` is one of: talk, lecture, vlog, gaming, cooking, other, unknown. The list is in `contracts/genres.py`.

`fixtures/` has a small fake example of each contract.

## Folders

```text
contracts/      file formats between modules, with validation
understanding/  ingest, speech to text, router, vision route, genre, shots
decision/       clip selection, scoring, ranking
product/        product shots and their templates
carousel/       carousel themes, layout checks, export
render/         vertical frame, captions, hook, thumbnails
api/            FastAPI backend for video jobs (queue and database planned)
web/            web app, sample data and local runner
eval/           evaluation scripts
fixtures/       fake example files for each contract
docs/           design specs, plans and images
```

Generated files go to `data/`, which is not in Git (work files in `data/work/<video_id>/`, caches in `data/cache/asr/`, `data/cache/vision/` and `data/cache/genre/`, model files in `data/models/`).

## Team

Final year project by three students.

| Person | Works on |
|---|---|
| Rameen Arshad | Understanding |
| Muhammad Ahmad | Decision, product, web app |
| Adina Fatima | Render, carousel, API |

### Workflow

- `main` is protected. Every change needs a pull request and one approval from another teammate.
- One feature, one branch, one pull request.
- A change to `contracts/`, `fixtures/` or `shared/` needs a review from all three of us.
