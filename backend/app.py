"""FastAPI application for the office access-control backend."""

from __future__ import annotations

import secrets
import sqlite3
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, AsyncIterator

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.exceptions import HTTPException as StarletteHTTPException

BASE_DIR = Path(__file__).resolve().parent
if __package__ in (None, ""):
    sys.path.insert(0, str(BASE_DIR.parent))

from backend.config import API_KEY, HOST, PORT, validate_production_secrets  # noqa: E402
from backend.admin_auth import (  # noqa: E402
    issue_admin_session,
    require_admin_session,
    revoke_admin_session,
)
from backend.controllers import (  # noqa: E402
    add_employee,
    cancel_face_scan,
    cancel_employee_photo_capture,
    delete_employee,
    get_employee,
    get_photo_capture_job,
    get_scan_job,
    list_employees,
    scan_face,
    scan_face_frame,
    scan_employee_photo_frame,
    regenerate_employee_pin,
    update_employee,
    verify_pin_access,
)
from backend.models import initialize_database  # noqa: E402
from backend.redis_state import validate_redis  # noqa: E402
from backend.services import (  # noqa: E402
    _expire_camera_session,
    start_face_workers,
    stop_face_workers,
)
from backend.views import (
    AdminLogin,
    EmployeeCreate,
    EmployeeUpdate,
    FaceScanFrame,
    PinVerify,
)  # noqa: E402


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    validate_production_secrets()
    validate_redis()
    initialize_database()
    start_face_workers()
    try:
        yield
    finally:
        stop_face_workers()


app = FastAPI(title="Biuro Access API", version="1.0.0", lifespan=lifespan)
bearer_scheme = HTTPBearer(auto_error=False)


def require_bearer_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> None:
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not API_KEY
        or not secrets.compare_digest(credentials.credentials, API_KEY)
    ):
        raise HTTPException(
            status_code=401,
            detail="Brak lub nieprawidłowy token Bearer.",
            headers={"WWW-Authenticate": "Bearer"},
        )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    message = exc.detail
    if exc.status_code == 404 and message == "Not Found":
        message = "Nie znaleziono endpointu."
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": message},
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def request_validation_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = exc.errors()
    if errors and errors[0].get("type") == "json_invalid":
        message = "Nieprawidłowy JSON."
    elif errors and errors[0].get("type") == "missing":
        missing = [str(error["loc"][-1]) for error in errors if error.get("type") == "missing"]
        message = "Brak wymaganych pól: " + ", ".join(missing)
    else:
        message = "Nieprawidłowe dane żądania."
    return JSONResponse(status_code=400, content={"error": message})


@app.exception_handler(sqlite3.Error)
async def database_error_handler(request: Request, exc: sqlite3.Error) -> JSONResponse:
    return JSONResponse(status_code=500, content={"error": "Błąd bazy danych."})


@app.get("/health")
def health() -> dict[str, str]:
    _expire_camera_session()
    return {"status": "ok"}


@app.post("/auth/login", dependencies=[Depends(require_bearer_token)])
def admin_login(data: AdminLogin) -> dict[str, object]:
    session = issue_admin_session(data.username, data.password)
    if session is None:
        raise HTTPException(status_code=401, detail="Nieprawidłowy login lub hasło.")
    return session


@app.get("/auth/me", dependencies=[Depends(require_bearer_token)])
def admin_session(
    username: Annotated[str, Depends(require_admin_session)],
) -> dict[str, str]:
    return {"username": username}


@app.post("/auth/logout", dependencies=[Depends(require_bearer_token)])
def admin_logout(
    _: Annotated[str, Depends(require_admin_session)],
    token: Annotated[str | None, Header(alias="X-Admin-Session")] = None,
) -> dict[str, bool]:
    if token:
        revoke_admin_session(token)
    return {"logged_out": True}


ADMIN_DEPENDENCIES = [
    Depends(require_bearer_token),
    Depends(require_admin_session),
]


@app.get("/employees", dependencies=ADMIN_DEPENDENCIES)
def employees() -> dict[str, object]:
    return list_employees()


@app.get("/employees/{employee_id}/photos", dependencies=ADMIN_DEPENDENCIES)
def employee_photos(employee_id: str) -> dict[str, object]:
    return get_photo_capture_job(employee_id)


@app.post(
    "/employees/{employee_id}/photos/frame",
    dependencies=ADMIN_DEPENDENCIES,
)
def employee_photo_frame(employee_id: str, data: FaceScanFrame) -> dict[str, object]:
    return scan_employee_photo_frame(employee_id, data)


@app.delete(
    "/employees/{employee_id}/photos",
    dependencies=ADMIN_DEPENDENCIES,
)
def cancel_employee_photos(employee_id: str) -> dict[str, bool]:
    return cancel_employee_photo_capture(employee_id)


@app.get("/employees/{employee_id}", dependencies=ADMIN_DEPENDENCIES)
def employee(employee_id: str) -> dict[str, object]:
    return get_employee(employee_id)


@app.post("/employees", status_code=202, dependencies=ADMIN_DEPENDENCIES)
def create_employee(data: EmployeeCreate) -> dict[str, object]:
    return add_employee(data)


@app.put("/employees/{employee_id}", dependencies=ADMIN_DEPENDENCIES)
def edit_employee(employee_id: str, data: EmployeeUpdate) -> dict[str, object]:
    return update_employee(employee_id, data)


@app.post("/employees/{employee_id}/pin", dependencies=ADMIN_DEPENDENCIES)
def new_employee_pin(employee_id: str) -> dict[str, object]:
    return regenerate_employee_pin(employee_id)


@app.delete("/employees/{employee_id}", dependencies=ADMIN_DEPENDENCIES)
def remove_employee(employee_id: str) -> dict[str, object]:
    return delete_employee(employee_id)


@app.post("/recognition/scan", status_code=202, dependencies=[Depends(require_bearer_token)])
def start_scan() -> dict[str, str]:
    return scan_face()


@app.post("/recognition/pin", dependencies=[Depends(require_bearer_token)])
def verify_pin(data: PinVerify, request: Request) -> dict[str, object]:
    forwarded_for = request.headers.get("X-Forwarded-For")
    client_host = (
        forwarded_for.split(",", 1)[0].strip()
        if forwarded_for
        else request.client.host if request.client else "unknown"
    )
    return verify_pin_access(data, client_host)


@app.post(
    "/recognition/scans/{scan_id}/frame",
    dependencies=[Depends(require_bearer_token)],
)
def scan_frame(scan_id: str, data: FaceScanFrame) -> dict[str, str]:
    return scan_face_frame(scan_id, data)


@app.delete(
    "/recognition/scans/{scan_id}",
    dependencies=[Depends(require_bearer_token)],
)
def cancel_scan(scan_id: str) -> dict[str, object]:
    return cancel_face_scan(scan_id)


@app.get("/recognition/scans/{scan_id}", dependencies=[Depends(require_bearer_token)])
def scan_status(scan_id: str) -> dict[str, object]:
    return get_scan_job(scan_id)


def main() -> None:
    import uvicorn

    print(f"Backend działa: http://{HOST}:{PORT}")
    uvicorn.run(app, host=HOST, port=PORT)


if __name__ == "__main__":
    main()
