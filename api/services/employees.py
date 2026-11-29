from uuid import UUID

from pydantic import ValidationError

from repositories.employee_cache import EmployeeCacheRepository
from repositories.employees import EmployeeRepository
from schemas.employees import (
    EmployeeCreate,
    EmployeeTelegramRead,
    EmployeeTelegramUpdate,
    EmployeeUpdate,
)
from services.bans import BanService


class EmployeeService:
    def __init__(
        self, repository: EmployeeRepository, cache: EmployeeCacheRepository, bans: BanService
    ):
        self._repository = repository
        self._cache = cache
        self._bans = bans

    async def create(self, data: EmployeeCreate, username: str | None = None):
        return await self._repository.create(
            data.telegram_id, data.first_name, data.last_name, username
        )

    async def get_by_telegram_id(self, telegram_id: int):
        await self._bans.ensure_allowed(telegram_id)
        cached = await self._get_cached(telegram_id)
        if cached is not None:
            return cached
        async with self._cache.lock(telegram_id):
            cached = await self._get_cached(telegram_id)
            if cached is not None:
                return cached
            employee = await self._repository.get_by_telegram_id(telegram_id)
            if employee is not None:
                await self._cache_employee(employee)
            return employee

    async def _cache_employee(self, employee) -> None:
        data = EmployeeTelegramRead.model_validate(employee)
        await self._cache.set(data.telegram_id, data.model_dump_json(exclude_computed_fields=True))

    async def _get_cached(self, telegram_id: int) -> EmployeeTelegramRead | None:
        cached = await self._cache.get(telegram_id)
        if cached is None:
            return None
        try:
            employee = EmployeeTelegramRead.model_validate_json(cached)
        except ValidationError:
            await self._cache.delete(telegram_id)
            return None
        if employee.telegram_id != telegram_id:
            await self._cache.delete(telegram_id)
            return None
        return employee

    async def delete(self, employee_id: UUID) -> None:
        employee = await self._repository.get_by_id(employee_id, for_update=True)
        if employee is None:
            raise LookupError("Employee not found")
        telegram_id = employee.telegram_id
        if telegram_id is None:
            await self._repository.delete(employee)
            return
        async with self._cache.lock(telegram_id):
            await self._cache.delete(telegram_id)
            await self._repository.delete(employee)

    async def update(self, employee_id: UUID, data: EmployeeUpdate):
        employee = await self._repository.get_by_id(employee_id, for_update=True)
        if employee is None:
            raise LookupError("Employee not found")
        changes = data.model_dump(exclude_unset=True)
        if "telegram_url" in changes:
            changes["telegram_contact_url"] = changes.pop("telegram_url")
        update_profile_name = bool(changes.keys() & {"first_name", "last_name"})
        if "one_c_name" in changes and employee.one_c_id is None:
            raise ValueError("Employee has no 1C record")
        if employee.one_c_id is not None and "one_c_name" not in changes and update_profile_name:
            current_first_name, _, current_last_name = employee.one_c_name.partition(" ")
            if (
                employee.first_name
                and employee.last_name
                and employee.one_c_name == f"{employee.first_name} {employee.last_name}"
            ):
                current_first_name, current_last_name = employee.first_name, employee.last_name
            first_name = changes.get("first_name", current_first_name)
            last_name = changes.get("last_name", current_last_name)
            full_name = " ".join(part.strip() for part in (first_name, last_name) if part and part.strip())
            if not full_name or len(full_name) > 255 or "\x00" in full_name:
                raise ValueError("Employee name must contain 1 to 255 characters")
            changes["one_c_name"] = full_name
        telegram_id = employee.telegram_id
        if telegram_id is None or not update_profile_name:
            return await self._repository.update_details(employee, changes)
        async with self._cache.lock(telegram_id):
            await self._cache.delete(telegram_id)
            employee = await self._repository.update_details(employee, changes)
            await self._cache_employee(employee)
            return employee

    async def update_from_telegram(
        self, telegram_id: int, data: EmployeeTelegramUpdate, *, refresh_username: bool = False
    ):
        employee = await self._repository.get_by_telegram_id(telegram_id, for_update=True)
        if employee is None:
            raise LookupError("Employee not found")
        async with self._cache.lock(telegram_id):
            await self._cache.delete(telegram_id)
            if not employee.is_parsed or (refresh_username and employee.username != data.username):
                employee = await self._repository.update_from_telegram(
                    employee, data.username, data.first_name, data.last_name,
                    include_names=not employee.is_parsed,
                )
            await self._cache_employee(employee)
            return employee

    async def get_all(self, page: int, page_size: int, include_unlinked: bool = False):
        items = await self._repository.get_all(
            (page - 1) * page_size, page_size, include_unlinked=include_unlinked
        )
        total = await self._repository.count(include_unlinked=include_unlinked)
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }
