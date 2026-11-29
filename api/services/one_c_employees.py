from uuid import UUID

from repositories.one_c_employees import OneCEmployeeRepository
from schemas.employees import employee_telegram_url
from schemas.one_c_employees import (
    OneCEmployeeCreate,
    OneCEmployeeFile,
    OneCEmployeeUpdate,
    OneCFileEmployee,
    OneCImportResult,
)


class OneCEmployeeService:
    def __init__(self, repository: OneCEmployeeRepository):
        self._repository = repository

    async def create(self, data: OneCEmployeeCreate):
        return await self._repository.create(data.external_id, data.name)

    async def get_by_id(self, external_id: UUID):
        return await self._repository.get_by_id(external_id)

    async def update(self, external_id: UUID, data: OneCEmployeeUpdate):
        return await self._repository.update_name(external_id, data.name)

    async def get_all(self, page: int, page_size: int):
        items, total = await self._repository.get_page((page - 1) * page_size, page_size)
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    async def bind_telegram(self, external_id: UUID, telegram_id: int):
        return await self._repository.bind_telegram(external_id, telegram_id)

    async def import_file(self, data: OneCEmployeeFile) -> OneCImportResult:
        rows = [(employee.external_id, employee.name) for employee in data.employees]
        created, updated, unchanged = await self._repository.import_file(rows)
        return OneCImportResult(created=created, updated=updated, unchanged=unchanged)

    async def export_file(self, page: int, page_size: int) -> tuple[OneCEmployeeFile, int]:
        employees, total = await self._repository.get_page((page - 1) * page_size, page_size)
        rows = [
            OneCFileEmployee(
                external_id=employee.one_c_id,
                name=employee.one_c_name,
                telegram_url=employee_telegram_url(employee.username, employee.telegram_id),
            )
            for employee in employees
        ]
        return OneCEmployeeFile(version=1, employees=rows), total
