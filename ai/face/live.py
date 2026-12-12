"""Persistent line-oriented face recognition worker."""

from __future__ import annotations

import base64
import binascii
import json
import sys
from pathlib import Path

import cv2
import numpy as np

from .models import load_models
from .service import delete_employee_profile, enroll_employee, identify_frame


def _write_response(payload: dict[str, object]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def serve_live_worker() -> int:
    try:
        load_models()
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        _write_response({"error": str(error)})
        return 2

    _write_response({"ready": True})
    for line in sys.stdin:
        try:
            request = json.loads(line)
            command = request.get("command") if isinstance(request, dict) else None
            if command == "shutdown":
                _write_response({"stopped": True})
                return 0
            if command == "delete":
                employee_id = request.get("employee_id")
                if not isinstance(employee_id, str):
                    raise ValueError("Brak prawidłowego ID pracownika.")
                _write_response({
                    "deleted": delete_employee_profile(employee_id),
                    "employee_id": employee_id,
                })
                continue
            if command == "train":
                employee_id = request.get("employee_id")
                folder = request.get("folder")
                if not isinstance(employee_id, str) or not isinstance(folder, str):
                    raise ValueError("Brak danych do utworzenia profilu twarzy.")
                _write_response({
                    "trained": True,
                    "employee_id": employee_id,
                    "images": enroll_employee(Path(folder), employee_id),
                })
                continue
            if command not in (None, "identify"):
                raise ValueError("Nieznane polecenie workera AI.")
            image = request.get("image") if isinstance(request, dict) else None
            if not isinstance(image, str) or not image:
                raise ValueError("Brak obrazu do rozpoznania.")
            image_bytes = base64.b64decode(image, validate=True)
            frame = cv2.imdecode(
                np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR
            )
            if frame is None:
                raise ValueError("Nie udało się odczytać obrazu do rozpoznania.")
            _write_response(identify_frame(frame))
        except (
            binascii.Error,
            json.JSONDecodeError,
            TypeError,
            ValueError,
            ImportError,
            KeyError,
            RuntimeError,
            OSError,
            cv2.error,
        ) as error:
            _write_response({"error": str(error)})
    return 0


if __name__ == "__main__":
    raise SystemExit(serve_live_worker())
