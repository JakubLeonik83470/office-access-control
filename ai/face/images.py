"""Image loading, face detection, and face embedding calculations."""

from pathlib import Path

import numpy as np

from .models import load_models


class FaceNotDetectedError(ValueError):
    pass


def normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    if not np.all(np.isfinite(norms)) or np.any(norms <= 1e-8):
        raise ValueError("Nie udało się wyznaczyć poprawnego wektora cech.")
    return vectors / norms


def calculate_embedding(image_path: Path, detector, recognizer) -> np.ndarray:
    import cv2

    image = cv2.imread(str(image_path))
    if image is None:
        raise ValueError(f"Nie udało się odczytać zdjęcia: {image_path}")

    return calculate_embedding_from_image(image, detector, recognizer)


def calculate_embedding_from_image(image: np.ndarray, detector, recognizer) -> np.ndarray:
    if image is None or image.size == 0:
        raise ValueError("Otrzymano pusty obraz do analizy.")
    height, width = image.shape[:2]
    detector.setInputSize((width, height))
    _, faces = detector.detect(image)
    if faces is None or len(faces) == 0:
        raise FaceNotDetectedError("Nie wykryto twarzy na obrazie.")

    face = max(faces, key=lambda detected: detected[2] * detected[3])
    aligned_face = recognizer.alignCrop(image, face)
    embedding = recognizer.feature(aligned_face).reshape(-1).astype(np.float32)
    return normalize(embedding)


