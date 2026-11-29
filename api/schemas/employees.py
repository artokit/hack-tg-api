from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

from utils.telegram import employee_telegram_url, normalize_telegram_contact

TelegramContactURL = Annotated[
    str,
    AfterValidator(normalize_telegram_contact),
    Field(examples=["username", "@username", "t.me/username", "https://t.me/username"]),
]


class EmployeeNames(BaseModel):
    first_name: str | None = Field(default=None, max_length=255)
    last_name: str | None = Field(default=None, max_length=255)


class EmployeeCreate(EmployeeNames):
    model_config = ConfigDict(extra="forbid")

    telegram_id: int | None = Field(default=None, gt=0, le=2**63 - 1)

    @model_validator(mode="after")
    def validate_manual_employee(self):
        if self.telegram_id is None:
            self.first_name = (self.first_name or "").strip() or None
            self.last_name = (self.last_name or "").strip() or None
            if not (self.first_name or self.last_name):
                raise ValueError("A first or last name is required without a Telegram ID")
        return self


class EmployeeProfileRead(EmployeeNames):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    telegram_id: int | None
    username: str | None
    is_parsed: bool
    created_at: datetime

    @computed_field
    @property
    def telegram_url(self) -> str | None:
        return employee_telegram_url(self.username, self.telegram_id)


class EmployeeTelegramRead(EmployeeProfileRead):
    telegram_id: int


class EmployeeRead(EmployeeProfileRead):
    one_c_id: UUID | None = None
    one_c_name: str | None = None
    telegram_contact_url: str | None = Field(default=None, exclude=True)

    @computed_field
    @property
    def telegram_url(self) -> str | None:
        return employee_telegram_url(self.username, self.telegram_id, self.telegram_contact_url)

    @computed_field
    @property
    def display_name(self) -> str:
        profile_name = " ".join(
            name.strip() for name in (self.first_name, self.last_name) if name and name.strip()
        )
        return (
            self.one_c_name
            or profile_name[:255].rstrip()
            or (self.username or "").strip()
            or (f"Telegram {self.telegram_id}" if self.telegram_id is not None else str(self.id))
        )


class EmployeeUpdate(EmployeeNames):
    model_config = ConfigDict(extra="forbid")

    one_c_name: str | None = Field(default=None, max_length=255, pattern=r"^[^\x00]+$")
    telegram_url: TelegramContactURL | None = None

    @field_validator("one_c_name", mode="before")
    @classmethod
    def validate_one_c_name(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("1C name must be a non-empty string")
        return value.strip()

    @model_validator(mode="after")
    def validate_names(self):
        if not self.model_fields_set:
            raise ValueError("At least one employee field must be provided")
        return self


class EmployeeTelegramUpdate(BaseModel):
    username: str | None = Field(max_length=255)
    first_name: str | None = Field(max_length=255)
    last_name: str | None = Field(max_length=255)


class EmployeePage(BaseModel):
    items: list[EmployeeRead]
    total: int
    page: int
    page_size: int
