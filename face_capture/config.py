"""Camera capture paths and settings."""

from pathlib import Path


PROJECT_DIRECTORY = Path(__file__).resolve().parent.parent
YUNET_MODEL_PATH = (
    PROJECT_DIRECTORY / "ai" / "models" / "face_detection_yunet_2023mar.onnx"
)
FACE_LANDMARKER_MODEL_PATH = (
    PROJECT_DIRECTORY / "face_capture" / "models" / "face_landmarker.task"
)

IMAGE_SIZE = 224
PHOTO_COUNT = 200
PHOTO_INTERVAL_SECONDS = 0.03
LIVENESS_TIMEOUT_SECONDS = 30
