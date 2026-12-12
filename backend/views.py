"""Request and response schemas for the JSON API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class RequestSchema(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class EmployeeCreate(RequestSchema):
    employee_id: str = Field(min_length=1, max_length=64, pattern=r"^[0-9]+$")
    first_name: str = Field(min_length=2, max_length=100)
    last_name: str = Field(min_length=2, max_length=100)
    pin: str = Field(min_length=8, max_length=8, pattern=r"^[0-9]{8}$")


class PinVerify(RequestSchema):
    pin: str = Field(min_length=8, max_length=8, pattern=r"^[0-9]{8}$")


class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class FaceScanFrame(RequestSchema):
    image: str = Field(min_length=1, max_length=200_000)
