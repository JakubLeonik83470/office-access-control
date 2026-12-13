"""Request and response schemas for the JSON API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class RequestSchema(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class EmployeeCreate(RequestSchema):
    first_name: str = Field(min_length=2, max_length=100)
    last_name: str = Field(min_length=2, max_length=100)


class EmployeeUpdate(RequestSchema):
    first_name: str = Field(min_length=2, max_length=100)
    last_name: str = Field(min_length=2, max_length=100)


class PinVerify(RequestSchema):
    pin: str = Field(min_length=3, max_length=4, pattern=r"^[0-9]{3,4}$")


class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class FaceScanFrame(RequestSchema):
    image: str = Field(min_length=1, max_length=200_000)
