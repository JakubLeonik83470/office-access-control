"""Persistence for enrolled employee face profiles."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import numpy as np

from .config import MODEL_DATABASE


def load_database() -> dict[str, np.ndarray]:
    if not MODEL_DATABASE.is_file():
        return {}
    with np.load(MODEL_DATABASE, allow_pickle=False) as archive:
        identifiers = archive["identyfikatory"].astype(str)
        vectors = archive["wzorce"]
    if (
        vectors.ndim != 2
        or len(identifiers) != len(vectors)
        or not np.all(np.isfinite(vectors))
    ):
        raise ValueError("Baza wzorców twarzy jest uszkodzona.")
    return {
        identifier: vector
        for identifier, vector in zip(identifiers, vectors)
    }


def save_database(database: dict[str, np.ndarray]) -> None:
    MODEL_DATABASE.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=MODEL_DATABASE.parent, suffix=".npz", delete=False
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            np.savez(
                temporary_file,
                identyfikatory=np.array(list(database), dtype=str),
                wzorce=np.stack(list(database.values())),
            )
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, MODEL_DATABASE)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
