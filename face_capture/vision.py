"""Face detection and image cropping for camera frames."""

from __future__ import annotations

import cv2

from face_capture.config import IMAGE_SIZE, YUNET_MODEL_PATH


def face_crop(frame, face_box, margin: float = 0.30):
    """Return a square 224x224 face crop with a small margin."""
    height, width = frame.shape[:2]
    x, y, face_width, face_height = (int(value) for value in face_box)
    side = max(face_width, face_height)
    side = max(1, int(round(side * (1.0 + 2.0 * margin))))
    center_x = x + face_width // 2
    center_y = y + face_height // 2
    left = center_x - side // 2
    top = center_y - side // 2
    right = left + side
    bottom = top + side

    pad_left = max(0, -left)
    pad_top = max(0, -top)
    pad_right = max(0, right - width)
    pad_bottom = max(0, bottom - height)
    if pad_left or pad_top or pad_right or pad_bottom:
        frame = cv2.copyMakeBorder(
            frame, pad_top, pad_bottom, pad_left, pad_right, cv2.BORDER_REPLICATE
        )
        left += pad_left
        right += pad_left
        top += pad_top
        bottom += pad_top

    crop = frame[top:bottom, left:right]
    if crop.size == 0:
        return None
    return cv2.resize(crop, (IMAGE_SIZE, IMAGE_SIZE), interpolation=cv2.INTER_AREA)


def load_camera_face_detector():
    if not YUNET_MODEL_PATH.is_file():
        raise RuntimeError(
            "Brakuje modelu YuNet. Uruchom przygotowanie modeli przed użyciem kamery."
        )
    if not hasattr(cv2, "FaceDetectorYN"):
        raise RuntimeError("Ta instalacja OpenCV nie udostępnia detektora YuNet.")
    try:
        return cv2.FaceDetectorYN.create(
            str(YUNET_MODEL_PATH), "", (320, 320), 0.7, 0.3, 5000
        )
    except cv2.error as error:
        raise RuntimeError(f"Nie udało się uruchomić detektora YuNet: {error}") from error


def detect_camera_face(detector, frame):
    height, width = frame.shape[:2]
    detector.setInputSize((width, height))
    _, faces = detector.detect(frame)
    if faces is None or len(faces) == 0:
        return None
    face = max(faces, key=lambda detected: detected[2] * detected[3])
    return face[:4]
