from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse

from depends import get_current_user, get_employee_service, require_bot_token
from schemas.bans import UserBannedRead
from schemas.employees import (
    EmployeeCreate,
    EmployeePage,
    EmployeeRead,
    EmployeeTelegramRead,
    EmployeeTelegramUpdate,
    EmployeeUpdate,
)
from services.employees import EmployeeService
from services.bans import UserBannedError
from utils.exceptions import BanUnavailableError, EmployeeCacheUnavailableError

router = APIRouter(tags=["employees"], dependencies=[Depends(get_current_user)])
private_router = APIRouter(
    prefix="/private", tags=["employees"], dependencies=[Depends(require_bot_token)]
)


@router.get("/employees", response_model=EmployeePage)
async def get_employees(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    include_unlinked: bool = True,
    service: EmployeeService = Depends(get_employee_service),
):
    return await service.get_all(page, page_size, include_unlinked)


@router.post(
    "/employees",
    response_model=EmployeeRead,
    status_code=201,
)
async def create_employee(
    data: EmployeeCreate,
    service: EmployeeService = Depends(get_employee_service),
):
    try:
        return await service.create(data)
    except ValueError as error:
        raise HTTPException(status_code=409, detail="Employee already exists") from error


@router.get(
    "/employees/by-telegram-id/{telegram_id}", response_model=EmployeeTelegramRead,
    responses={429: {"model": UserBannedRead}},
)
@private_router.get(
    "/employees/by-telegram-id/{telegram_id}", response_model=EmployeeTelegramRead,
    responses={429: {"model": UserBannedRead}},
)
async def get_employee_by_telegram_id(
    telegram_id: int,
    service: EmployeeService = Depends(get_employee_service),
):
    try:
        employee = await service.get_by_telegram_id(telegram_id)
    except UserBannedError as error:
        return JSONResponse(
            status_code=429,
            content=UserBannedRead(retry_after_seconds=error.retry_after_seconds).model_dump(),
            headers={"Retry-After": str(error.retry_after_seconds)},
        )
    except BanUnavailableError as error:
        raise HTTPException(status_code=503, detail="Ban storage unavailable") from error
    except EmployeeCacheUnavailableError as error:
        raise HTTPException(status_code=503, detail="Employee cache unavailable") from error
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    return employee


@private_router.patch(
    "/employees/by-telegram-id/{telegram_id}", response_model=EmployeeTelegramRead
)
async def update_employee_from_telegram(
    telegram_id: int,
    data: EmployeeTelegramUpdate,
    refresh_username: bool = False,
    service: EmployeeService = Depends(get_employee_service),
):
    try:
        return await service.update_from_telegram(telegram_id, data, refresh_username=refresh_username)
    except LookupError as error:
        raise HTTPException(status_code=404, detail="Employee not found") from error
    except EmployeeCacheUnavailableError as error:
        raise HTTPException(status_code=503, detail="Employee cache unavailable") from error


@router.patch(
    "/employees/{employee_id}", response_model=EmployeeRead, summary="Изменить данные сотрудника"
)
async def update_employee(
    employee_id: UUID,
    data: EmployeeUpdate = Body(
        openapi_examples={
            "last_name": {"summary": "Изменить фамилию", "value": {"last_name": "Соколова"}},
            "one_c_name": {
                "summary": "Задать полное имя для 1С",
                "value": {"one_c_name": "Анна Соколова"},
            },
            "telegram_url": {
                "summary": "Сохранить ссылку Telegram",
                "value": {"telegram_url": "@example_employee"},
            },
        },
    ),
    service: EmployeeService = Depends(get_employee_service),
):
    try:
        return await service.update(employee_id, data)
    except LookupError as error:
        raise HTTPException(status_code=404, detail="Employee not found") from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except EmployeeCacheUnavailableError as error:
        raise HTTPException(status_code=503, detail="Employee cache unavailable") from error


@router.delete("/employees/{employee_id}", status_code=204)
async def delete_employee(
    employee_id: UUID,
    service: EmployeeService = Depends(get_employee_service),
):
    try:
        await service.delete(employee_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail="Employee not found") from error
    except EmployeeCacheUnavailableError as error:
        raise HTTPException(status_code=503, detail="Employee cache unavailable") from error
    return Response(status_code=204)
