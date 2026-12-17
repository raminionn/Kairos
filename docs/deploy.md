# Deploy the full app on one server

The web app runs the real Python modules on the same machine (`KAIROS_LOCAL=1`).
So all three features work: long to short, product shots and carousels.
The `Dockerfile` in the repo root builds everything into one image. It runs on CPU only.

## What the server needs

| | Minimum | Better |
|---|---|---|
| RAM | 4 GB | 8 GB (Whisper and the cut-out model are loaded at the same time) |
| CPU | 2 cores | 4 cores |
| Disk | 20 GB | 40 GB (image about 7.5 GB, models about 1 GB, uploads) |

A video of 10 minutes takes a few minutes on CPU. A product shot or a carousel takes under a minute.

## Run it

```bash
docker build -t kairos .
docker run -d --name kairos --restart unless-stopped -p 3000:3000 \
  -e OPENROUTER_API_KEY=your-key \
  -v kairos-data:/app/data kairos
```

Open `http://<server-ip>:3000`.

The first video downloads the Whisper model and the first product shot downloads the cut-out model.
Both are kept in the `kairos-data` volume, so this happens one time.

## Limits

- Jobs are kept in memory. A restart forgets them, but their files stay in `/app/data/jobs`.
- There is no login. Anyone with the link can start jobs and spend the OpenRouter credit.
  Share the link only with the people who need it, and set a spending limit on the OpenRouter key.
- Upload size is set by the app: 2 GB for a video, 20 MB for an image.
