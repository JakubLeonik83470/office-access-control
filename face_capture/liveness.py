"""MediaPipe-based blink verification for live API scans."""

from __future__ import annotations

import time

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from face_capture.config import FACE_LANDMARKER_MODEL_PATH

OPEN_FRAMES_REQUIRED = 3
CLOSED_FRAMES_REQUIRED = 2
REOPEN_FRAMES_REQUIRED = 2


class LivenessVerifier:
    def __init__(self):
        if not FACE_LANDMARKER_MODEL_PATH.is_file():
            raise RuntimeError(
                f"Brakuje modelu kontroli mrugnięcia: {FACE_LANDMARKER_MODEL_PATH}"
            )
        options = vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(
                model_asset_path=str(FACE_LANDMARKER_MODEL_PATH)
            ),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            output_face_blendshapes=True,
        )
        self.landmarker = vision.FaceLandmarker.create_from_options(options)
        self.last_timestamp = 0
        self.reset()

    def reset(self) -> None:
        self.stage = "waiting-for-face"
        self.open_frames = 0
        self.missing_face_frames = 0
        self.closed_frames = 0
        self.reopen_frames = 0

    def process(self, frame) -> tuple[bool, str]:
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        timestamp = max(int(time.monotonic() * 1000), self.last_timestamp + 1)
        self.last_timestamp = timestamp
        result = self.landmarker.detect_for_video(
            mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame),
            timestamp,
        )
        if not result.face_landmarks:
            self.missing_face_frames += 1
            if self.missing_face_frames > 5:
                self.stage = "waiting-for-face"
                self.open_frames = 0
                self.closed_frames = 0
                self.reopen_frames = 0
            return False, self.stage_message

        self.missing_face_frames = 0
        if not result.face_blendshapes or not result.face_blendshapes[0]:
            raise RuntimeError("Model twarzy nie zwrócił danych o mruganiu oczami.")
        blink_scores = {
            category.category_name: category.score
            for category in result.face_blendshapes[0]
            if category.category_name is not None and category.score is not None
        }
        try:
            left_blink = blink_scores["eyeBlinkLeft"]
            right_blink = blink_scores["eyeBlinkRight"]
        except KeyError as error:
            raise RuntimeError("Model twarzy nie zwrócił danych o mruganiu oczami.") from error

        eyes_open = left_blink <= 0.45 and right_blink <= 0.45
        eyes_closed = (
            (left_blink >= 0.45 and right_blink >= 0.45)
            or (
                max(left_blink, right_blink) >= 0.65
                and min(left_blink, right_blink) >= 0.2
            )
        )

        if self.stage == "waiting-for-face":
            self.stage = "waiting-for-open-eyes"
        elif self.stage == "waiting-for-open-eyes":
            self.open_frames = self.open_frames + 1 if eyes_open else 0
            if self.open_frames >= OPEN_FRAMES_REQUIRED:
                self.stage = "waiting-for-blink"
        elif self.stage == "waiting-for-blink":
            self.closed_frames = self.closed_frames + 1 if eyes_closed else 0
            if self.closed_frames >= CLOSED_FRAMES_REQUIRED:
                self.stage = "waiting-for-reopen"
                self.closed_frames = 0
        elif self.stage == "waiting-for-reopen":
            self.reopen_frames = self.reopen_frames + 1 if eyes_open else 0
            if self.reopen_frames >= REOPEN_FRAMES_REQUIRED:
                self.stage = "passed"

        return self.stage == "passed", self.stage_message

    @property
    def stage_message(self) -> str:
        return {
            "waiting-for-face": "Ustaw twarz w kadrze.",
            "waiting-for-open-eyes": "Twarz wykryta. Patrz w kamerę.",
            "waiting-for-blink": "Twarz wykryta — mrugnij.",
            "waiting-for-reopen": "Mrugnięcie zauważone — otwórz oczy.",
            "passed": "Kontrola żywości zaliczona.",
        }[self.stage]

    def close(self) -> None:
        self.landmarker.close()
