"""Subprocess and camera sessions for liveness and face enrollment."""

from __future__ import annotations

import base64
import binascii
import json
import logging
import os
import queue
import subprocess
import tempfile
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from backend.config import PROJECT_DIR, camera_python
from face_capture.config import (
    PHOTO_COUNT,
    PHOTO_INTERVAL_SECONDS,
)
from face_capture.vision import detect_camera_face, face_crop

logger = logging.getLogger(__name__)
WORKER_STARTUP_TIMEOUT_SECONDS = 60
WORKER_RESPONSE_TIMEOUT_SECONDS = 30
WORKER_SHUTDOWN_TIMEOUT_SECONDS = 2


class JsonLineWorker:
    def __init__(
        self,
        command: list[str],
        response_timeout: float = WORKER_RESPONSE_TIMEOUT_SECONDS,
    ) -> None:
        if response_timeout <= 0:
            raise ValueError("Limit czasu odpowiedzi procesu musi być dodatni.")
        self.process = subprocess.Popen(
            command,
            cwd=PROJECT_DIR,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        self.lock = threading.RLock()
        self.closed = False
        self.response_timeout = response_timeout
        self.responses: queue.Queue[str | None] = queue.Queue()
        self.stderr_lines: deque[str] = deque(maxlen=40)
        self.stdout_reader = threading.Thread(target=self._drain_stdout, daemon=True)
        self.stderr_reader = threading.Thread(target=self._drain_stderr, daemon=True)
        self.stdout_reader.start()
        self.stderr_reader.start()
        try:
            ready = self._read_response(
                "Nie udało się uruchomić procesu rozpoznawania.",
                timeout=WORKER_STARTUP_TIMEOUT_SECONDS,
            )
            if ready.get("ready") is not True:
                message = ready.get("error")
                raise RuntimeError(
                    message
                    if isinstance(message, str)
                    else "Proces rozpoznawania nie jest gotowy."
                )
        except Exception:
            self.close()
            raise

    def _drain_stdout(self) -> None:
        if self.process.stdout is None:
            self.responses.put(None)
            return
        try:
            for line in self.process.stdout:
                self.responses.put(line)
        except OSError:
            pass
        finally:
            self.responses.put(None)

    def _drain_stderr(self) -> None:
        if self.process.stderr is None:
            return
        for line in self.process.stderr:
            self.stderr_lines.append(line.rstrip())

    def _stderr_message(self, fallback: str) -> str:
        return "\n".join(self.stderr_lines).strip() or fallback

    def _terminate_process(self) -> None:
        if self.process.poll() is not None:
            return
        self.process.terminate()
        try:
            self.process.wait(timeout=WORKER_SHUTDOWN_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=WORKER_SHUTDOWN_TIMEOUT_SECONDS)

    def _read_response(
        self, fallback: str, timeout: float | None = None
    ) -> dict[str, Any]:
        try:
            response_line = self.responses.get(
                timeout=self.response_timeout if timeout is None else timeout
            )
        except queue.Empty as error:
            self._terminate_process()
            raise RuntimeError(
                self._stderr_message(
                    f"{fallback} Przekroczono limit czasu odpowiedzi."
                )
            ) from error
        if not response_line:
            raise RuntimeError(self._stderr_message(fallback))
        try:
            response = json.loads(response_line)
        except json.JSONDecodeError as error:
            self._terminate_process()
            raise RuntimeError(
                "Proces rozpoznawania zwrócił nieprawidłową odpowiedź."
            ) from error
        if not isinstance(response, dict):
            self._terminate_process()
            raise RuntimeError("Proces rozpoznawania zwrócił nieprawidłową odpowiedź.")
        return response

    def request(
        self,
        payload: dict[str, object],
        response_timeout: float | None = None,
    ) -> dict[str, Any]:
        with self.lock:
            if self.closed or self.process.poll() is not None:
                details = "\n".join(self.stderr_lines).strip()
                raise RuntimeError(details or "Proces rozpoznawania już się zakończył.")
            if self.process.stdin is None or self.process.stdout is None:
                raise RuntimeError("Proces rozpoznawania nie ma kanału komunikacji.")
            try:
                self.process.stdin.write(json.dumps(payload) + "\n")
                self.process.stdin.flush()
            except OSError as error:
                self._terminate_process()
                raise RuntimeError(
                    self._stderr_message("Nie udało się wysłać żądania do procesu AI.")
                ) from error
            response = self._read_response(
                "Proces rozpoznawania przerwał pracę.",
                timeout=response_timeout,
            )
            if isinstance(response.get("error"), str):
                raise RuntimeError(response["error"])
            return response

    def close(self) -> None:
        with self.lock:
            if self.closed:
                return
            self.closed = True
            if self.process.poll() is None:
                if self.process.stdin:
                    try:
                        self.process.stdin.write(json.dumps({"command": "shutdown"}) + "\n")
                        self.process.stdin.flush()
                        self._read_response(
                            "Proces rozpoznawania nie potwierdził zamknięcia.",
                            timeout=WORKER_SHUTDOWN_TIMEOUT_SECONDS,
                        )
                    except (OSError, RuntimeError) as error:
                        logger.debug("Nie udało się zamknąć procesu AI łagodnie: %s", error)
                    self.process.stdin.close()
                try:
                    self.process.wait(timeout=WORKER_SHUTDOWN_TIMEOUT_SECONDS)
                except subprocess.TimeoutExpired:
                    self._terminate_process()
            for pipe in (self.process.stdin, self.process.stdout, self.process.stderr):
                if pipe:
                    pipe.close()
        self.stdout_reader.join(timeout=1)
        self.stderr_reader.join(timeout=1)

    @property
    def is_running(self) -> bool:
        return not self.closed and self.process.poll() is None


class PersistentLivenessWorker:
    def __init__(self) -> None:
        self.worker = JsonLineWorker(
            [camera_python(), "-m", "face_capture.live"]
        )
        self.active_scan_id: str | None = None
        self.started_at = 0.0
        self.last_active = 0.0

    def start_scan(self, scan_id: str) -> None:
        with self.worker.lock:
            if self.active_scan_id is not None:
                raise RuntimeError("Trwa już inne skanowanie twarzy.")
            response = self.worker.request({"command": "start"})
            if response.get("started") is not True:
                raise RuntimeError("Proces kontroli mrugnięcia nie rozpoczął skanowania.")
            self.active_scan_id = scan_id
            self.started_at = time.monotonic()
            self.last_active = self.started_at

    def process_frame(self, scan_id: str, image: str) -> dict[str, Any]:
        if self.active_scan_id != scan_id:
            raise RuntimeError("To skanowanie nie jest już aktywne.")
        response = self.worker.request({"image": image})
        self.last_active = time.monotonic()
        return response

    def stop_scan(self, scan_id: str) -> None:
        with self.worker.lock:
            if self.active_scan_id != scan_id:
                return
            try:
                self.worker.request({"command": "reset"})
            finally:
                self.active_scan_id = None

    def close(self) -> None:
        self.worker.close()
        self.active_scan_id = None


class LiveFaceScanSession:
    def __init__(self, scan_id: str, worker: PersistentLivenessWorker) -> None:
        self.scan_id = scan_id
        self.worker = worker
        self.started_at = time.monotonic()
        self.last_active = self.started_at
        self.closed = False
        worker.start_scan(scan_id)

    def process_frame(self, image: str) -> dict[str, Any]:
        if self.closed:
            raise RuntimeError("Kontrola mrugnięcia jest już zakończona.")
        response = self.worker.process_frame(self.scan_id, image)
        self.last_active = time.monotonic()
        return response

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.worker.stop_scan(self.scan_id)


class EmployeePhotoCaptureSession:
    def __init__(
        self,
        employee: dict[str, Any],
        worker: PersistentLivenessWorker,
        detector: Any,
    ) -> None:
        self.employee = employee
        self.employee_id = employee["employee_id"]
        self.temp_directory = tempfile.TemporaryDirectory(
            prefix="biuro-enrollment-"
        )
        self.photo_directory = Path(self.temp_directory.name) / self.employee_id
        try:
            self.photo_directory.mkdir()
            self.liveness_session: LiveFaceScanSession | None = LiveFaceScanSession(
                f"enrollment-{uuid.uuid4().hex}", worker
            )
        except (OSError, RuntimeError):
            self.temp_directory.cleanup()
            raise
        self.detector = detector
        self.photos_saved = 0
        self.started_at = time.monotonic()
        self.last_active = self.started_at
        self.last_capture_at = 0.0
        self.closed = False

    def process_frame(self, image: str) -> dict[str, Any]:
        if not image or len(image) > 200_000:
            raise ValueError("Obraz z kamery ma nieprawidłowy rozmiar.")
        try:
            image_bytes = base64.b64decode(image, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ValueError("Otrzymano nieprawidłowy obraz z kamery.") from error
        if not image_bytes or len(image_bytes) > 150_000:
            raise ValueError("Obraz z kamery ma nieprawidłowy rozmiar.")
        frame = cv2.imdecode(
            np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR
        )
        if frame is None:
            raise ValueError("Nie udało się odczytać obrazu z kamery.")

        self.last_active = time.monotonic()
        if self.liveness_session is not None:
            response = self.liveness_session.process_frame(image)
            if response.get("status") != "passed":
                return {
                    "status": "verifying",
                    "message": response.get("message", "Trwa kontrola żywości."),
                    "photos_saved": 0,
                }
            self.liveness_session.close()
            self.liveness_session = None

        selected_face = detect_camera_face(self.detector, frame)
        if (
            selected_face is not None
            and time.monotonic() - self.last_capture_at >= PHOTO_INTERVAL_SECONDS
        ):
            image_crop = face_crop(frame, selected_face)
            if image_crop is None:
                raise RuntimeError("Nie udało się wykadrować twarzy.")
            success, encoded = cv2.imencode(
                ".jpg",
                image_crop,
                [cv2.IMWRITE_JPEG_QUALITY, 95],
            )
            if not success:
                raise RuntimeError("Nie udało się przygotować zdjęcia twarzy.")
            destination = self.photo_directory / f"{self.photos_saved + 1}.jpg"
            destination.write_bytes(encoded.tobytes())
            self.photos_saved += 1
            self.last_capture_at = time.monotonic()

        if self.photos_saved == PHOTO_COUNT:
            return {
                "status": "training",
                "message": "Zdjęcia zebrane. Tworzę profil twarzy.",
                "photos_saved": self.photos_saved,
            }

        if selected_face is None:
            message = "Ustaw twarz w kadrze."
        else:
            message = "Twarz wykryta. Zbieranie zdjęć..."
        return {
            "status": "capturing",
            "message": message,
            "photos_saved": self.photos_saved,
        }

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        if self.liveness_session is not None:
            self.liveness_session.close()
            self.liveness_session = None
        self.temp_directory.cleanup()
