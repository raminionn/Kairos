"""Model files that are downloaded once into data/models and checked with sha256.

A file is only kept if its sha256 matches, so a broken or changed download is never used.
"""

import hashlib
import os
from pathlib import Path
from typing import Optional

import httpx

from understanding import config
from understanding.config import FACES, FaceSettings
from understanding.ingest import sha256_file

TIMEOUT_S = 60
CHUNK_SIZE = 1024 * 1024


class ModelFileError(Exception):
    """The model file could not be downloaded or did not match its sha256."""


def download(url: str, sha256: str, dst: Path, client: Optional[httpx.Client] = None) -> None:
    """Download url into dst through a temp file. dst only appears if the sha256 matches."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    digest = hashlib.sha256()
    own_client = client is None
    client = client or httpx.Client(timeout=TIMEOUT_S, follow_redirects=True)
    try:
        with client.stream("GET", url) as response:
            if response.status_code != 200:
                raise ModelFileError(f"download of {url} failed with HTTP {response.status_code}")
            with open(tmp, "wb") as f:
                for chunk in response.iter_bytes(CHUNK_SIZE):
                    digest.update(chunk)
                    f.write(chunk)
        if digest.hexdigest() != sha256:
            raise ModelFileError(f"{dst.name} from {url} has sha256 {digest.hexdigest()}, expected {sha256}")
        os.replace(tmp, dst)
    except httpx.HTTPError as e:
        raise ModelFileError(f"download of {url} failed: {e}") from e
    finally:
        tmp.unlink(missing_ok=True)
        if own_client:
            client.close()


def ensure_model(file_name: str, url: str, sha256: str, models_dir: Optional[Path] = None,
                 client: Optional[httpx.Client] = None) -> Path:
    """Path to a checked model file, downloading it first if it is missing or does not match."""
    path = Path(models_dir or config.MODELS_DIR) / file_name
    if path.is_file() and sha256_file(path) == sha256:
        return path
    download(url, sha256, path, client)
    return path


def face_model(settings: FaceSettings = FACES, models_dir: Optional[Path] = None,
               client: Optional[httpx.Client] = None) -> Path:
    """The YuNet face model, downloaded on first use."""
    return ensure_model(settings.model_file, settings.model_url, settings.model_sha256, models_dir, client)
