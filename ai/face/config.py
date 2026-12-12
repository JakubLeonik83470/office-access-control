"""Paths and recognition settings used by the face-recognition package."""

import os
from pathlib import Path


AI_DIRECTORY = Path(__file__).resolve().parent.parent
MODEL_DIRECTORY = Path(os.environ.get("AI_MODEL_DIRECTORY", AI_DIRECTORY / "models"))
MODEL_DATABASE = Path(
    os.environ.get("AI_MODEL_DATABASE", AI_DIRECTORY / "baza_twarzy_sface.npz")
)
SUPPORTED_IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".webp"}
def _bounded_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError as error:
        raise ValueError(f"{name} musi być liczbą.") from error
    if not 0 <= value <= 1:
        raise ValueError(f"{name} musi mieścić się w zakresie 0-1.")
    return value


MATCH_THRESHOLD = _bounded_float("FACE_MATCH_THRESHOLD", 0.363)
MIN_MATCH_MARGIN = _bounded_float("FACE_MATCH_MARGIN", 0.01)
MIN_ENROLLMENT_IMAGES = 20

MODEL_DOWNLOADS = (
    (
        "face_detection_yunet_2023mar.onnx",
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    (
        "face_recognition_sface_2021dec.onnx",
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    ),
)
