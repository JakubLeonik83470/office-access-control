"""Download, verify, and load the YuNet and SFace models."""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.request import urlopen

from .config import MODEL_DOWNLOADS, MODEL_DIRECTORY


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as model_file:
        for chunk in iter(lambda: model_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_models() -> tuple[Path, Path]:
    MODEL_DIRECTORY.mkdir(parents=True, exist_ok=True)
    model_paths = []
    for filename, url, expected_sha256 in MODEL_DOWNLOADS:
        model_path = MODEL_DIRECTORY / filename
        if model_path.is_file():
            if _file_sha256(model_path) != expected_sha256:
                raise ValueError(f"Suma kontrolna modelu jest nieprawidłowa: {model_path}")
            model_paths.append(model_path)
            continue

        print(f"Pobieranie modelu: {filename}", file=sys.stderr)
        temporary_path: Path | None = None
        try:
            with urlopen(url, timeout=120) as response:
                with tempfile.NamedTemporaryFile(
                    dir=MODEL_DIRECTORY, suffix=".onnx.tmp", delete=False
                ) as temporary_file:
                    temporary_path = Path(temporary_file.name)
                    digest = hashlib.sha256()
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        temporary_file.write(chunk)
                        digest.update(chunk)
                    temporary_file.flush()
                    os.fsync(temporary_file.fileno())

            if digest.hexdigest() != expected_sha256:
                raise ValueError(
                    f"Pobrany model ma nieprawidłową sumę kontrolną: {filename}"
                )
            os.replace(temporary_path, model_path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
        model_paths.append(model_path)

    return model_paths[0], model_paths[1]


@lru_cache(maxsize=1)
def load_models() -> tuple[Any, Any]:
    import cv2

    detector_path, recognizer_path = ensure_models()
    detector = cv2.FaceDetectorYN.create(
        str(detector_path), "", (320, 320), 0.8, 0.3, 5000
    )
    recognizer = cv2.FaceRecognizerSF.create(str(recognizer_path), "")
    return detector, recognizer
