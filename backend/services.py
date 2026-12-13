"""Background tasks integrating the camera and face-recognition modules."""

from __future__ import annotations

import base64
import binascii
import logging
import sqlite3
import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable

from backend.config import ai_python
from backend.face_workers import (
    EmployeePhotoCaptureSession,
    JsonLineWorker,
    LiveFaceScanSession,
    PersistentLivenessWorker,
    WORKER_RESPONSE_TIMEOUT_SECONDS,
)
from backend.models import EmployeeModel
from face_capture.config import (
    FACE_LANDMARKER_MODEL_PATH,
    LIVENESS_TIMEOUT_SECONDS,
    PHOTO_COUNT,
)
from face_capture.vision import load_camera_face_detector

logger = logging.getLogger(__name__)
photo_capture_jobs: dict[str, dict[str, Any]] = {}
face_scan_jobs: dict[str, dict[str, Any]] = {}
active_camera_session: EmployeePhotoCaptureSession | LiveFaceScanSession | None = None
photo_capture_jobs_lock = threading.Lock()
face_scan_jobs_lock = threading.Lock()
active_camera_session_lock = threading.Lock()
ai_model_lock = threading.Lock()
face_workers_lock = threading.Lock()
live_liveness_worker: PersistentLivenessWorker | None = None
live_recognition_worker: JsonLineWorker | None = None
background_executor: ThreadPoolExecutor | None = None
AI_PROFILE_OPERATION_TIMEOUT_SECONDS = 120


def start_face_workers() -> None:
    global background_executor, live_liveness_worker, live_recognition_worker
    with face_workers_lock:
        if (
            live_liveness_worker is not None
            and live_liveness_worker.worker.is_running
            and live_recognition_worker is not None
            and live_recognition_worker.is_running
        ):
            if background_executor is None:
                background_executor = ThreadPoolExecutor(
                    max_workers=2, thread_name_prefix="face-task"
                )
            return
        if live_liveness_worker is not None:
            live_liveness_worker.close()
            live_liveness_worker = None
        if live_recognition_worker is not None:
            live_recognition_worker.close()
            live_recognition_worker = None
        liveness_future = None
        recognition_future = None
        try:
            with ThreadPoolExecutor(max_workers=2) as executor:
                liveness_future = executor.submit(PersistentLivenessWorker)
                recognition_future = executor.submit(
                    JsonLineWorker, [ai_python(), "-m", "ai.face.live"]
                )
                liveness = liveness_future.result()
                recognition = recognition_future.result()
        except Exception:
            for worker_future in (liveness_future, recognition_future):
                if worker_future is None or not worker_future.done():
                    continue
                try:
                    worker_future.result().close()
                except Exception as cleanup_error:
                    logger.warning("Sprzątanie procesu AI nie powiodło się: %s", cleanup_error)
            raise
        live_liveness_worker = liveness
        live_recognition_worker = recognition
        background_executor = ThreadPoolExecutor(
            max_workers=2, thread_name_prefix="face-task"
        )


def stop_face_workers() -> None:
    global active_camera_session, background_executor
    global live_liveness_worker, live_recognition_worker
    with face_workers_lock:
        executor = background_executor
        background_executor = None
    if executor is not None:
        executor.shutdown(wait=True, cancel_futures=False)

    with active_camera_session_lock:
        pending_session = active_camera_session
        active_camera_session = None
    if isinstance(pending_session, LiveFaceScanSession):
        pending_session.close()
    elif isinstance(pending_session, EmployeePhotoCaptureSession):
        _fail_photo_capture(
            pending_session, "Backend został zamknięty podczas zbierania zdjęć."
        )
    with face_workers_lock:
        liveness = live_liveness_worker
        recognition = live_recognition_worker
        live_liveness_worker = None
        live_recognition_worker = None
    if liveness is not None:
        liveness.close()
    if recognition is not None:
        recognition.close()


def _submit_background_task(
    function: Callable[..., Any], *args: Any
) -> Future[Any]:
    with face_workers_lock:
        if background_executor is None:
            raise RuntimeError("Procesy twarzy nie są uruchomione.")
        return background_executor.submit(function, *args)


def _request_ai(
    payload: dict[str, object],
    timeout: float = WORKER_RESPONSE_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    start_face_workers()
    with ai_model_lock:
        if live_recognition_worker is None:
            raise RuntimeError("Proces rozpoznawania twarzy nie jest gotowy.")
        return live_recognition_worker.request(payload, response_timeout=timeout)


def delete_face_profile(employee_id: str) -> bool:
    response = _request_ai(
        {"command": "delete", "employee_id": employee_id},
    )
    deleted = response.get("deleted")
    if not isinstance(deleted, bool):
        raise RuntimeError("Moduł AI zwrócił nieprawidłowy wynik usuwania profilu.")
    return deleted


def _fail_photo_capture(
    session: EmployeePhotoCaptureSession, message: str
) -> None:
    employee_id = session.employee_id
    session.close()
    try:
        EmployeeModel.release_pin_reservation(employee_id)
    except sqlite3.Error as error:
        message = f"{message} Nie udało się zwolnić rezerwacji PIN-u: {error}"
    with photo_capture_jobs_lock:
        photo_capture_jobs[employee_id] = {
            "status": "failed",
            "error": message,
            "employee_created": False,
        }


def _train_employee_profile(session: EmployeePhotoCaptureSession) -> None:
    employee_id = session.employee_id
    employee_created = False
    try:
        with photo_capture_jobs_lock:
            photo_capture_jobs[employee_id] = {
                "status": "training",
                "photos_saved": PHOTO_COUNT,
                "employee_created": False,
            }
        training = _request_ai(
            {
                "command": "train",
                "folder": str(session.photo_directory),
                "employee_id": employee_id,
            },
            AI_PROFILE_OPERATION_TIMEOUT_SECONDS,
        )
        if training.get("trained") is not True:
            raise RuntimeError("Moduł AI nie potwierdził utworzenia profilu.")
        EmployeeModel.create(session.employee)
        employee_created = True
        job = {
            "status": "completed",
            "photos_saved": PHOTO_COUNT,
            "model_trained": True,
            "employee_created": True,
        }
    except (OSError, RuntimeError, sqlite3.Error, ValueError) as error:
        message = f"Nie można dokończyć dodawania pracownika: {error}"
        if not employee_created:
            try:
                delete_face_profile(employee_id)
            except RuntimeError as cleanup_error:
                message += f" Nie udało się usunąć niedokończonego profilu: {cleanup_error}"
        job = {
            "status": "failed",
            "error": message,
            "employee_created": employee_created,
        }
    finally:
        session.close()

    if not employee_created:
        try:
            EmployeeModel.release_pin_reservation(employee_id)
        except sqlite3.Error as error:
            job["error"] = (
                f"{job.get('error', 'Dodawanie pracownika nie powiodło się')} "
                f"Nie udało się zwolnić rezerwacji PIN-u: {error}"
            )
    with photo_capture_jobs_lock:
        photo_capture_jobs[employee_id] = job


def _expire_camera_session() -> None:
    global active_camera_session
    now = time.monotonic()
    with active_camera_session_lock:
        session = active_camera_session
        if session is None:
            return
        expired = now - session.last_active > 45
        if isinstance(session, EmployeePhotoCaptureSession):
            expired = expired or (
                session.liveness_session is not None
                and now - session.started_at > LIVENESS_TIMEOUT_SECONDS
            )
        else:
            expired = expired or now - session.started_at > LIVENESS_TIMEOUT_SECONDS
        if not expired:
            return
        active_camera_session = None

    if isinstance(session, EmployeePhotoCaptureSession):
        _fail_photo_capture(session, "Zbieranie zdjęć wygasło.")
    else:
        session.close()
        with face_scan_jobs_lock:
            face_scan_jobs[session.scan_id] = {
                "status": "failed",
                "error": "Kontrola mrugnięcia wygasła z powodu limitu czasu lub braku klatek.",
            }


def start_photo_capture(employee: dict[str, Any]) -> bool:
    global active_camera_session
    _expire_camera_session()
    start_face_workers()
    detector = load_camera_face_detector()
    employee_id, pin = EmployeeModel.reserve_new_employee_pin()
    employee["employee_id"] = employee_id
    employee["pin"] = pin
    session: EmployeePhotoCaptureSession | None = None
    try:
        with active_camera_session_lock:
            if active_camera_session is not None:
                EmployeeModel.release_pin_reservation(employee_id)
                return False
            if live_liveness_worker is None:
                raise RuntimeError("Proces kontroli mrugnięcia nie jest gotowy.")
            session = EmployeePhotoCaptureSession(
                employee, live_liveness_worker, detector
            )
            active_camera_session = session
        with photo_capture_jobs_lock:
            photo_capture_jobs[employee_id] = {
                "status": "verifying",
                "photos_saved": 0,
                "employee_created": False,
            }
    except (OSError, RuntimeError, sqlite3.Error):
        if session is not None:
            session.close()
        EmployeeModel.release_pin_reservation(employee_id)
        raise
    return True


def process_employee_photo_frame(employee_id: str, image: str) -> dict[str, Any]:
    global active_camera_session
    _expire_camera_session()
    with active_camera_session_lock:
        session = active_camera_session
        if not isinstance(session, EmployeePhotoCaptureSession) or (
            session.employee_id != employee_id
        ):
            raise KeyError("Nie znaleziono aktywnego zbierania zdjęć.")
        try:
            response = session.process_frame(image)
        except RuntimeError as error:
            active_camera_session = None
            _fail_photo_capture(session, str(error))
            raise

        if response["status"] == "verifying":
            with photo_capture_jobs_lock:
                photo_capture_jobs[employee_id] = {
                    "status": "verifying",
                    "photos_saved": 0,
                    "employee_created": False,
                }
            return response
        if response["status"] == "capturing":
            with photo_capture_jobs_lock:
                photo_capture_jobs[employee_id] = {
                    "status": "capturing",
                    "photos_saved": response["photos_saved"],
                    "employee_created": False,
                }
            return response

        active_camera_session = None
        with photo_capture_jobs_lock:
            photo_capture_jobs[employee_id] = {
                "status": "training",
                "photos_saved": PHOTO_COUNT,
                "employee_created": False,
            }
    try:
        _submit_background_task(_train_employee_profile, session)
    except RuntimeError as error:
        _fail_photo_capture(
            session, f"Nie udało się uruchomić tworzenia profilu twarzy: {error}"
        )
        raise RuntimeError("Nie udało się uruchomić tworzenia profilu twarzy.") from error
    return response


def cancel_photo_capture(employee_id: str) -> bool:
    global active_camera_session
    with active_camera_session_lock:
        session = active_camera_session
        if not isinstance(session, EmployeePhotoCaptureSession) or (
            session.employee_id != employee_id
        ):
            return False
        active_camera_session = None
    _fail_photo_capture(session, "Zbieranie zdjęć anulowano.")
    return True


def scan_face(scan_id: str, image: str) -> None:
    with face_scan_jobs_lock:
        face_scan_jobs[scan_id] = {"status": "scanning"}
    try:
        if live_recognition_worker is None:
            raise RuntimeError("Proces rozpoznawania twarzy nie jest gotowy.")

        with ai_model_lock:
            result = live_recognition_worker.request({"image": image})
        if not isinstance(result.get("recognized"), bool):
            raise ValueError("Moduł AI zwrócił nieprawidłowy wynik.")
        ambiguous = result.get("ambiguous", False)
        if not isinstance(ambiguous, bool):
            raise ValueError("Moduł AI zwrócił nieprawidłowy status dopasowania.")
        for field in ("similarity", "margin", "threshold"):
            value = result.get(field)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, (int, float))
            ):
                raise ValueError(f"Moduł AI zwrócił nieprawidłowe pole {field}.")
        employee_id = result.get("employee_id")
        if employee_id is not None and not isinstance(employee_id, str):
            raise ValueError("Moduł AI zwrócił nieprawidłowe ID pracownika.")
        job: dict[str, Any] = {
            "status": "completed",
            "recognized": bool(result.get("recognized")),
            "ambiguous": ambiguous,
            "employee_id": employee_id,
            "similarity": result.get("similarity"),
            "margin": result.get("margin"),
            "threshold": result.get("threshold"),
        }
        if employee_id:
            employee = EmployeeModel.get(employee_id)
            job["employee"] = employee
            job["allowed"] = employee is not None
        else:
            job["allowed"] = False
    except (OSError, RuntimeError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        job = {"status": "failed", "error": str(exc)}
    with face_scan_jobs_lock:
        face_scan_jobs[scan_id] = job


def start_face_scan() -> str:
    global active_camera_session
    if not FACE_LANDMARKER_MODEL_PATH.is_file():
        raise FileNotFoundError("Nie znaleziono modelu kontroli mrugnięcia.")
    _expire_camera_session()
    start_face_workers()
    scan_id = uuid.uuid4().hex
    with active_camera_session_lock:
        if active_camera_session is not None:
            raise RuntimeError(
                "Trwa już inne skanowanie lub zbieranie zdjęć twarzy."
            )
        if live_liveness_worker is None:
            raise RuntimeError("Proces kontroli mrugnięcia nie jest gotowy.")
        session = LiveFaceScanSession(scan_id, live_liveness_worker)
        active_camera_session = session
    with face_scan_jobs_lock:
        face_scan_jobs[scan_id] = {"status": "liveness"}
    return scan_id


def process_face_scan_frame(scan_id: str, image: str) -> dict[str, str]:
    global active_camera_session
    if not image or len(image) > 200_000:
        raise ValueError("Obraz z kamery ma nieprawidłowy rozmiar.")
    try:
        image_bytes = base64.b64decode(image, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError("Otrzymano nieprawidłowy obraz z kamery.") from error
    if not image_bytes or len(image_bytes) > 150_000:
        raise ValueError("Obraz z kamery ma nieprawidłowy rozmiar.")

    _expire_camera_session()
    with active_camera_session_lock:
        session = active_camera_session
        if (
            not isinstance(session, LiveFaceScanSession)
            or session.scan_id != scan_id
        ):
            with face_scan_jobs_lock:
                job = face_scan_jobs.get(scan_id)
            if job and job.get("status") == "failed":
                raise RuntimeError(
                    str(job.get("error", "Kontrola mrugnięcia zakończona."))
                )
            raise KeyError("Nie znaleziono aktywnej kontroli mrugnięcia.")
        try:
            response = session.process_frame(image)
        except RuntimeError as error:
            active_camera_session = None
            session.close()
            with face_scan_jobs_lock:
                face_scan_jobs[scan_id] = {"status": "failed", "error": str(error)}
            raise

        if response.get("status") == "passed":
            active_camera_session = None
            session.close()
            with face_scan_jobs_lock:
                face_scan_jobs[scan_id] = {"status": "scanning"}
            try:
                _submit_background_task(scan_face, scan_id, image)
            except RuntimeError as error:
                with face_scan_jobs_lock:
                    face_scan_jobs[scan_id] = {
                        "status": "failed",
                        "error": "Nie udało się uruchomić rozpoznawania twarzy.",
                    }
                raise RuntimeError(
                    "Nie udało się uruchomić rozpoznawania twarzy."
                ) from error
            return {"status": "scanning", "stage": "recognition"}

        stage = response.get("stage")
        if response.get("status") != "liveness" or not isinstance(stage, str):
            active_camera_session = None
            session.close()
            with face_scan_jobs_lock:
                face_scan_jobs[scan_id] = {
                    "status": "failed",
                    "error": "Moduł kamery zwrócił nieprawidłowy etap kontroli mrugnięcia.",
                }
            raise RuntimeError("Moduł kamery zwrócił nieprawidłowy etap kontroli mrugnięcia.")
        with face_scan_jobs_lock:
            face_scan_jobs[scan_id] = {"status": "liveness"}
        return {"status": "liveness", "stage": stage}


def cancel_face_scan(scan_id: str) -> bool:
    global active_camera_session
    with active_camera_session_lock:
        session = active_camera_session
        if (
            not isinstance(session, LiveFaceScanSession)
            or session.scan_id != scan_id
        ):
            return False
        active_camera_session = None
    session.close()
    with face_scan_jobs_lock:
        face_scan_jobs[scan_id] = {
            "status": "failed",
            "error": "Skanowanie anulowano.",
        }
    return True


def get_photo_capture_job(employee_id: str) -> dict[str, Any] | None:
    _expire_camera_session()
    with photo_capture_jobs_lock:
        return photo_capture_jobs.get(employee_id)


def get_face_scan_job(scan_id: str) -> dict[str, Any] | None:
    with face_scan_jobs_lock:
        return face_scan_jobs.get(scan_id)
