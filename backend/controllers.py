"""MVC controllers for employee and recognition API operations."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from backend.models import EmployeeModel
from backend.services import (
    cancel_photo_capture as cancel_photo_capture_session,
    cancel_face_scan as cancel_face_scan_session,
    delete_face_profile,
    get_face_scan_job,
    get_photo_capture_job as lookup_photo_capture_job,
    process_face_scan_frame as handle_face_scan_frame,
    process_employee_photo_frame as handle_employee_photo_frame,
    start_face_scan,
    start_photo_capture,
)
from backend.views import EmployeeCreate, EmployeeUpdate, FaceScanFrame, PinVerify
from backend.redis_state import pin_attempt_limited, reset_pin_attempts



def list_employees() -> dict[str, Any]:
    return {"employees": EmployeeModel.list()}


def get_employee(employee_id: str) -> dict[str, Any]:
    employee = EmployeeModel.get(employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono pracownika.")
    return {"employee": employee}


def update_employee(
    employee_id: str,
    data: EmployeeUpdate,
) -> dict[str, Any]:
    employee = EmployeeModel.update(
        employee_id,
        data.first_name,
        data.last_name,
    )
    if employee is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono pracownika.")
    return {"employee": employee}


def regenerate_employee_pin(employee_id: str) -> dict[str, Any]:
    employee = EmployeeModel.regenerate_pin(employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono pracownika.")
    return {"employee": employee}


def get_photo_capture_job(employee_id: str) -> dict[str, Any]:
    job = lookup_photo_capture_job(employee_id)
    if job is None:
        raise HTTPException(
            status_code=404, detail="Nie znaleziono zadania zbierania zdjęć."
        )
    return job


def add_employee(data: EmployeeCreate) -> dict[str, Any]:
    employee = data.model_dump()
    try:
        started = start_photo_capture(employee)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (OSError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not started:
        raise HTTPException(
            status_code=409,
            detail="Dodawanie pracownika już trwa.",
        )
    return {
        "employee_id": employee["employee_id"],
        "pin": employee["pin"],
        "photo_capture": {"status": "verifying"},
    }


def scan_employee_photo_frame(
    employee_id: str, data: FaceScanFrame
) -> dict[str, Any]:
    try:
        return handle_employee_photo_frame(employee_id, data.image)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


def cancel_employee_photo_capture(employee_id: str) -> dict[str, bool]:
    return {
        "cancelled": cancel_photo_capture_session(employee_id),
    }


def verify_pin_access(data: PinVerify, client_host: str) -> dict[str, Any]:
    if pin_attempt_limited(client_host):
        raise HTTPException(
            status_code=429,
            detail="Zbyt wiele prób PIN. Spróbuj ponownie za minutę.",
        )

    employee = EmployeeModel.authenticate_pin(data.pin)
    if employee is not None:
        reset_pin_attempts(client_host)
        return {"allowed": True, "employee": employee}
    return {"allowed": False}


def delete_employee(employee_id: str) -> dict[str, Any]:
    employee_exists = EmployeeModel.get(employee_id) is not None
    employee_deleted = employee_exists and EmployeeModel.delete(employee_id)
    if employee_exists and not employee_deleted:
        raise HTTPException(status_code=404, detail="Nie znaleziono pracownika.")
    try:
        profile_deleted = delete_face_profile(employee_id)
    except RuntimeError as error:
        message = str(error)
        if employee_deleted:
            message = (
                "Pracownik został usunięty z bazy, ale jego profil twarzy pozostał. "
                f"Powtórz operację, aby ponowić sprzątanie profilu. Szczegóły: {error}"
            )
        raise HTTPException(status_code=503, detail=message) from error
    if not employee_deleted and not profile_deleted:
        raise HTTPException(status_code=404, detail="Nie znaleziono pracownika.")
    return {
        "deleted": True,
        "employee_id": employee_id,
        "employee_deleted": employee_deleted,
        "profile_deleted": profile_deleted,
    }


def scan_face() -> dict[str, str]:
    try:
        scan_id = start_face_scan()
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"scan_id": scan_id, "status": "liveness"}


def scan_face_frame(scan_id: str, data: FaceScanFrame) -> dict[str, str]:
    try:
        return handle_face_scan_frame(scan_id, data.image)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def cancel_face_scan(scan_id: str) -> dict[str, object]:
    cancelled = cancel_face_scan_session(scan_id)
    if cancelled:
        return {"cancelled": True}
    job = get_face_scan_job(scan_id)
    if job is None:
        raise HTTPException(
            status_code=404, detail="Nie znaleziono zadania skanowania twarzy."
        )
    return {"cancelled": False, "status": job["status"]}


def get_scan_job(scan_id: str) -> dict[str, Any]:
    job = get_face_scan_job(scan_id)
    if job is None:
        raise HTTPException(
            status_code=404, detail="Nie znaleziono zadania skanowania twarzy."
        )
    return job
