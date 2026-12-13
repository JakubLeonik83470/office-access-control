"""SQLite employee model."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from backend.config import (
    DB_PATH,
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_ADMIN_USERNAME,
)

PASSWORD_HASH_ITERATIONS = 600_000
PIN_HASH_ITERATIONS = 600_000
PIN_SALT_SIZE = 16


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize_database() -> None:
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS employees (
                employee_id TEXT PRIMARY KEY,
                first_name TEXT NOT NULL,
                last_name TEXT NOT NULL,
                pin_hash BLOB UNIQUE,
                pin TEXT,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            )
        """)
        employee_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(employees)")
        }
        if "pin" not in employee_columns:
            db.execute("ALTER TABLE employees ADD COLUMN pin TEXT")
        db.execute("""
            CREATE TABLE IF NOT EXISTS pin_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                salt BLOB NOT NULL
            )
        """)
        db.execute(
            "INSERT OR IGNORE INTO pin_settings (id, salt) VALUES (1, ?)",
            (secrets.token_bytes(PIN_SALT_SIZE),),
        )
        db.execute("""
            CREATE TABLE IF NOT EXISTS employee_pin_reservations (
                employee_id TEXT PRIMARY KEY,
                pin_hash BLOB NOT NULL UNIQUE,
                pin TEXT
            )
        """)
        reservation_columns = {
            row["name"]
            for row in db.execute("PRAGMA table_info(employee_pin_reservations)")
        }
        if "pin" not in reservation_columns:
            db.execute(
                "ALTER TABLE employee_pin_reservations ADD COLUMN pin TEXT"
            )
        db.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS employees_pin_hash_unique
            ON employees(pin_hash)
        """)
        existing_rows = db.execute(
            "SELECT employee_id, pin FROM employees"
        ).fetchall()
        used_pin_hashes = {
            row["pin_hash"]
            for row in db.execute(
                "SELECT pin_hash FROM employees "
                "UNION ALL "
                "SELECT pin_hash FROM employee_pin_reservations"
            )
            if row["pin_hash"] is not None
        }
        for employee_row in existing_rows:
            pin = employee_row["pin"]
            if pin is not None and len(pin) in (3, 4) and pin.isdigit():
                continue
            while True:
                pin_length = secrets.choice((3, 4))
                pin = f"{secrets.randbelow(10 ** pin_length):0{pin_length}d}"
                pin_hash = EmployeeModel._pin_hash(db, pin)
                if pin_hash not in used_pin_hashes:
                    break
            db.execute(
                "UPDATE employees SET pin = ?, pin_hash = ? "
                "WHERE employee_id = ?",
                (pin, pin_hash, employee_row["employee_id"]),
            )
            used_pin_hashes.add(pin_hash)
        db.execute("DELETE FROM employee_pin_reservations")
        db.execute("""
            CREATE TABLE IF NOT EXISTS administrators (
                username TEXT PRIMARY KEY COLLATE NOCASE,
                password_salt BLOB NOT NULL,
                password_hash BLOB NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            )
        """)
        has_administrator = db.execute(
            "SELECT 1 FROM administrators LIMIT 1"
        ).fetchone()
        if not has_administrator:
            salt = secrets.token_bytes(16)
            password_hash = hashlib.pbkdf2_hmac(
                "sha256",
                DEFAULT_ADMIN_PASSWORD.encode("utf-8"),
                salt,
                PASSWORD_HASH_ITERATIONS,
            )
            db.execute(
                "INSERT INTO administrators (username, password_salt, password_hash) "
                "VALUES (?, ?, ?)",
                (DEFAULT_ADMIN_USERNAME, salt, password_hash),
            )


def employee_dict(row: sqlite3.Row, include_pin: bool = False) -> dict[str, Any]:
    employee = {
        "employee_id": row["employee_id"],
        "first_name": row["first_name"],
        "last_name": row["last_name"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if include_pin:
        employee["pin"] = row["pin"] if "pin" in row.keys() else None
    return employee


class EmployeeModel:
    @staticmethod
    def _pin_hash(db: sqlite3.Connection, pin: str) -> bytes:
        row = db.execute("SELECT salt FROM pin_settings WHERE id = 1").fetchone()
        if row is None:
            raise RuntimeError("Nie skonfigurowano bezpiecznego magazynu PIN-ów.")
        return hashlib.pbkdf2_hmac(
            "sha256", pin.encode("ascii"), row["salt"], PIN_HASH_ITERATIONS
        )

    @staticmethod
    def reserve_new_employee_pin() -> tuple[str, str]:
        try:
            with connect() as db:
                db.execute("BEGIN IMMEDIATE")
                while True:
                    employee_id = secrets.token_hex(6).upper()
                    existing_id = db.execute(
                        "SELECT 1 FROM employees WHERE employee_id = ? "
                        "UNION ALL "
                        "SELECT 1 FROM employee_pin_reservations "
                        "WHERE employee_id = ? LIMIT 1",
                        (employee_id, employee_id),
                    ).fetchone()
                    if existing_id is None:
                        break

                for _ in range(11_000):
                    pin_length = secrets.choice((3, 4))
                    pin = f"{secrets.randbelow(10 ** pin_length):0{pin_length}d}"
                    pin_hash = EmployeeModel._pin_hash(db, pin)
                    existing = db.execute(
                        "SELECT 1 FROM employees WHERE pin_hash = ? "
                        "UNION ALL "
                        "SELECT 1 FROM employee_pin_reservations WHERE pin_hash = ? "
                        "LIMIT 1",
                        (pin_hash, pin_hash),
                    ).fetchone()
                    if existing is None:
                        break
                else:
                    raise RuntimeError("Brak wolnych PIN-ów do przypisania.")

                db.execute(
                    "INSERT INTO employee_pin_reservations "
                    "(employee_id, pin_hash, pin) VALUES (?, ?, ?)",
                    (employee_id, pin_hash, pin),
                )
                return employee_id, pin
        except sqlite3.IntegrityError as exc:
            raise ValueError(
                "Ten PIN lub ID jest już używane przez innego pracownika."
            ) from exc

    @staticmethod
    def release_pin_reservation(employee_id: str) -> None:
        with connect() as db:
            db.execute(
                "DELETE FROM employee_pin_reservations WHERE employee_id = ?",
                (employee_id,),
            )

    @staticmethod
    def authenticate_pin(pin: str) -> dict[str, Any] | None:
        with connect() as db:
            pin_hash = EmployeeModel._pin_hash(db, pin)
            row = db.execute(
                "SELECT * FROM employees WHERE pin_hash = ?", (pin_hash,)
            ).fetchone()
        return employee_dict(row) if row else None

    @staticmethod
    def list() -> list[dict[str, Any]]:
        with connect() as db:
            rows = db.execute(
                "SELECT * FROM employees ORDER BY last_name, first_name"
            ).fetchall()
        return [employee_dict(row, include_pin=True) for row in rows]

    @staticmethod
    def get(employee_id: str) -> dict[str, Any] | None:
        with connect() as db:
            row = db.execute(
                "SELECT * FROM employees WHERE employee_id = ?", (employee_id,)
            ).fetchone()
        return employee_dict(row, include_pin=True) if row else None

    @staticmethod
    def create(employee: dict[str, Any]) -> None:
        with connect() as db:
            reservation = db.execute(
                "SELECT pin_hash, pin FROM employee_pin_reservations "
                "WHERE employee_id = ?",
                (employee["employee_id"],),
            ).fetchone()
            if reservation is None:
                raise RuntimeError("Nie znaleziono rezerwacji PIN-u pracownika.")
            db.execute(
                "INSERT INTO employees "
                "(employee_id, first_name, last_name, pin_hash, pin) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    employee["employee_id"],
                    employee["first_name"],
                    employee["last_name"],
                    reservation["pin_hash"],
                    reservation["pin"],
                ),
            )
            db.execute(
                "DELETE FROM employee_pin_reservations WHERE employee_id = ?",
                (employee["employee_id"],),
            )

    @staticmethod
    def delete(employee_id: str) -> bool:
        with connect() as db:
            cursor = db.execute(
                "DELETE FROM employees WHERE employee_id = ?", (employee_id,)
            )
        return cursor.rowcount > 0

    @staticmethod
    def update(
        employee_id: str,
        first_name: str,
        last_name: str,
    ) -> dict[str, Any] | None:
        with connect() as db:
            cursor = db.execute(
                "UPDATE employees "
                "SET first_name = ?, last_name = ?, updated_at = "
                "strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
                "WHERE employee_id = ?",
                (first_name, last_name, employee_id),
            )
            if cursor.rowcount == 0:
                return None
            row = db.execute(
                "SELECT * FROM employees WHERE employee_id = ?", (employee_id,)
            ).fetchone()
        return employee_dict(row, include_pin=True) if row else None

    @staticmethod
    def regenerate_pin(employee_id: str) -> dict[str, Any] | None:
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            employee = db.execute(
                "SELECT 1 FROM employees WHERE employee_id = ?", (employee_id,)
            ).fetchone()
            if employee is None:
                return None

            for _ in range(11_000):
                pin_length = secrets.choice((3, 4))
                pin = f"{secrets.randbelow(10 ** pin_length):0{pin_length}d}"
                pin_hash = EmployeeModel._pin_hash(db, pin)
                conflict = db.execute(
                    "SELECT 1 FROM employees WHERE pin_hash = ? "
                    "UNION ALL "
                    "SELECT 1 FROM employee_pin_reservations "
                    "WHERE pin_hash = ? LIMIT 1",
                    (pin_hash, pin_hash),
                ).fetchone()
                if conflict is None:
                    break
            else:
                raise RuntimeError("Brak wolnych PIN-ów do przypisania.")

            db.execute(
                "UPDATE employees SET pin = ?, pin_hash = ?, updated_at = "
                "strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE employee_id = ?",
                (pin, pin_hash, employee_id),
            )
            row = db.execute(
                "SELECT * FROM employees WHERE employee_id = ?", (employee_id,)
            ).fetchone()
        return employee_dict(row, include_pin=True) if row else None


class AdminModel:
    @staticmethod
    def authenticate(username: str, password: str) -> bool:
        with connect() as db:
            row = db.execute(
                "SELECT password_salt, password_hash FROM administrators "
                "WHERE username = ? COLLATE NOCASE",
                (username,),
            ).fetchone()

        salt = row["password_salt"] if row else bytes(16)
        expected_hash = row["password_hash"] if row else bytes(32)
        actual_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            PASSWORD_HASH_ITERATIONS,
        )
        return row is not None and hmac.compare_digest(actual_hash, expected_hash)
