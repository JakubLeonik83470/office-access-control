"""Line-oriented live liveness worker used by the API backend."""

from __future__ import annotations

import base64
import binascii
import json
import sys

import cv2
import numpy as np

from face_capture.liveness import LivenessVerifier


def _write_response(payload: dict[str, object]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def serve_live_worker() -> int:
    try:
        verifier = LivenessVerifier()
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        _write_response({"error": str(error)})
        return 2

    try:
        _write_response({"ready": True})
        for line in sys.stdin:
            try:
                request = json.loads(line)
                command = request.get("command") if isinstance(request, dict) else None
                if command == "start":
                    verifier.reset()
                    _write_response({"started": True})
                    continue
                if command == "reset":
                    verifier.reset()
                    _write_response({"reset": True})
                    continue
                if command == "shutdown":
                    _write_response({"stopped": True})
                    return 0
                image = request.get("image") if isinstance(request, dict) else None
                if not isinstance(image, str) or not image:
                    raise ValueError("Brak obrazu z kamery.")
                image_bytes = base64.b64decode(image, validate=True)
                frame = cv2.imdecode(
                    np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR
                )
                if frame is None:
                    raise ValueError("Nie udało się odczytać obrazu z kamery.")
                passed, message = verifier.process(frame)
            except (
                binascii.Error,
                json.JSONDecodeError,
                TypeError,
                ValueError,
                RuntimeError,
            ) as error:
                _write_response({"error": str(error)})
                continue

            _write_response(
                {
                    "status": "passed" if passed else "liveness",
                    "stage": verifier.stage,
                    "message": message,
                }
            )
    finally:
        verifier.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(serve_live_worker())
