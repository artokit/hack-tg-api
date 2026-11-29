from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import ValidationError

from depends import authorize_one_c_exchange, get_current_user, get_one_c_employee_service
from schemas.one_c_employees import (
    OneCEmployeeCreate,
    OneCEmployeeFile,
    OneCEmployeePage,
    OneCEmployeeRead,
    OneCEmployeeTelegramBind,
    OneCEmployeeUpdate,
    OneCImportResult,
)
from services.one_c_employees import OneCEmployeeService

router = APIRouter(
    prefix="/integrations/1c/employees",
    tags=["Сотрудники из 1С"],
    dependencies=[Depends(authorize_one_c_exchange)],
)
admin_router = APIRouter(
    prefix="/employees", tags=["employees"], dependencies=[Depends(get_current_user)],
)


@router.get("", response_model=OneCEmployeePage, include_in_schema=False)
async def get_employees(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    service: OneCEmployeeService = Depends(get_one_c_employee_service),
):
    return await service.get_all(page, page_size)


@router.post("/files/import", response_model=OneCImportResult, summary="Загрузить JSON из 1С")
async def import_employees_file(
    file: UploadFile = File(...),
    service: OneCEmployeeService = Depends(get_one_c_employee_service),
):
    size_limit = 5 * 1024 * 1024
    content = await file.read(size_limit + 1)
    if len(content) > size_limit:
        raise HTTPException(status_code=413, detail="Файл превышает 5 МиБ")
    try:
        data = OneCEmployeeFile.model_validate_json(content.decode("utf-8-sig"))
    except UnicodeDecodeError as error:
        raise HTTPException(status_code=422, detail="Требуется JSON в кодировке UTF-8") from error
    except ValidationError as error:
        raise HTTPException(
            status_code=422,
            detail=error.errors(include_input=False, include_context=False, include_url=False),
        ) from error
    return await service.import_file(data)


@router.get("/files/export", response_model=OneCEmployeeFile, summary="Скачать сотрудников для 1С")
async def export_employees_file(
    response: Response,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=1000, ge=1, le=1000),
    service: OneCEmployeeService = Depends(get_one_c_employee_service),
):
    data, total = await service.export_file(page, page_size)
    response.headers["Content-Disposition"] = f'attachment; filename="employees-{page}.json"'
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Total-Pages"] = str((total + page_size - 1) // page_size)
    return data


@admin_router.put(
    "/by-1c-id/{external_id}/telegram", response_model=OneCEmployeeRead,
    summary="Связать сотрудника 1С с Telegram по ID",
)
async def bind_employee_telegram(
    external_id: UUID,
    data: OneCEmployeeTelegramBind,
    service: OneCEmployeeService = Depends(get_one_c_employee_service),
):
    try:
        return await service.bind_telegram(external_id, data.telegram_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail="Employee not found") from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/{external_id}", response_model=OneCEmployeeRead, summary="Найти по UUID из 1С")
async def get_employee(
    external_id: UUID,
    service: OneCEmployeeService = Depends(get_one_c_employee_service),
):
    employee = await service.get_by_id(external_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    return employee


@router.post("", response_model=OneCEmployeeRead, status_code=201, summary="Добавить сотрудника из 1С")
async def create_employee(
    data: OneCEmployeeCreate,
    service: OneCEmployeeService = Depends(get_one_c_employee_service),
):
    employee = await service.create(data)
    if employee is None:
        raise HTTPException(status_code=409, detail="Employee already exists")
    return employee


@router.patch("/{external_id}", response_model=OneCEmployeeRead, summary="Обновить имя сотрудника")
async def update_employee(
    external_id: UUID,
    data: OneCEmployeeUpdate,
    service: OneCEmployeeService = Depends(get_one_c_employee_service),
):
    employee = await service.update(external_id, data)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    return employee
