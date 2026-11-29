from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from schemas.employees import TelegramContactURL
from utils.telegram import employee_telegram_url


class OneCEmployeeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(
        min_length=1, max_length=255, pattern=r"^[^\x00]+$", examples=["Анна Соколова"],
    )
    telegram_url: TelegramContactURL | None = None


class OneCEmployeeCreate(OneCEmployeeUpdate):
    external_id: UUID = Field(examples=["f20e1c72-50fb-11ee-be56-0242ac120002"])


class OneCEmployeeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    external_id: UUID = Field(validation_alias="one_c_id")
    name: str = Field(validation_alias="one_c_name")
    employee_id: UUID = Field(validation_alias="id")
    telegram_id: int | None
    username: str | None
    telegram_contact_url: str | None = Field(default=None, exclude=True)

    @computed_field
    @property
    def telegram_url(self) -> str | None:
        return employee_telegram_url(self.username, self.telegram_id, self.telegram_contact_url)


class OneCEmployeeTelegramBind(BaseModel):
    model_config = ConfigDict(extra="forbid")

    telegram_id: int = Field(strict=True, gt=0, le=2**63 - 1)


class OneCFileEmployee(OneCEmployeeCreate):
    telegram_id: int | None = None


class OneCEmployeeFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(strict=True, ge=1, le=1)
    employees: list[OneCFileEmployee] = Field(max_length=5000)

    @model_validator(mode="after")
    def validate_external_ids(self):
        if len({employee.external_id for employee in self.employees}) != len(self.employees):
            raise ValueError("Repeated employee UUID in the file")
        return self


class OneCImportResult(BaseModel):
    created: int
    updated: int
    unchanged: int
