from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import Uuid, any_, bindparam, func, or_, select, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Employee
from utils.telegram import employee_telegram_url


class OneCEmployeeRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_by_id(self, external_id: UUID, *, for_update: bool = False) -> Employee | None:
        query = (
            select(Employee)
            .where(Employee.one_c_id == external_id)
            .execution_options(populate_existing=True)
        )
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def create(self, external_id: UUID, name: str, telegram_url: str | None) -> Employee | None:
        async with self._write(exclusive=True):
            if await self.get_by_id(external_id) is not None:
                return None
            employee = await self._session.get(Employee, external_id, populate_existing=True)
            if employee is None or employee.one_c_id is not None:
                employee = Employee()
                self._session.add(employee)
            employee.one_c_id = external_id
            self._apply_fields(employee, name, telegram_url)
            return employee

    async def update(self, external_id: UUID, name: str, telegram_url: str | None) -> Employee | None:
        async with self._write():
            employee = await self.get_by_id(external_id, for_update=True)
            if employee is not None:
                self._apply_fields(employee, name, telegram_url)
            return employee

    @staticmethod
    def _apply_fields(employee: Employee, name: str, telegram_url: str | None) -> bool:
        changed = employee.one_c_name != name
        employee.one_c_name = name
        current_url = employee_telegram_url(
            employee.username, employee.telegram_id, employee.telegram_contact_url
        )
        if telegram_url is not None and telegram_url != current_url:
            employee.telegram_contact_url = telegram_url
            changed = True
        return changed

    async def import_file(self, rows: list[tuple[UUID, str, str | None]]) -> tuple[int, int, int]:
        external_ids = {external_id for external_id, _, _ in rows}
        if len(external_ids) != len(rows):
            raise ValueError("Duplicate 1C employee ID")
        async with self._write(exclusive=True):
            ids = any_(bindparam("ids", type_=ARRAY(Uuid())))
            query = select(Employee).where(
                or_(Employee.one_c_id == ids, (Employee.id == ids) & Employee.one_c_id.is_(None))
            )
            employees = (await self._session.scalars(query, {"ids": list(external_ids)})).all()
            by_external_id = {employee.one_c_id: employee for employee in employees if employee.one_c_id}
            by_project_id = {employee.id: employee for employee in employees if employee.one_c_id is None}
            created = updated = 0
            for external_id, name, telegram_url in rows:
                employee = by_external_id.get(external_id) or by_project_id.get(external_id)
                if employee is None:
                    employee = Employee(one_c_id=external_id)
                    self._apply_fields(employee, name, telegram_url)
                    self._session.add(employee)
                    created += 1
                    continue
                linked = employee.one_c_id is None
                employee.one_c_id = external_id
                if self._apply_fields(employee, name, telegram_url) or linked:
                    updated += 1
            return created, updated, len(rows) - created - updated

    async def bind_telegram(self, external_id: UUID, telegram_id: int) -> Employee:
        async with self._write(exclusive=True):
            employee = await self.get_by_id(external_id)
            if employee is None:
                raise LookupError("1C employee not found")
            if employee.telegram_id == telegram_id:
                return employee
            if employee.telegram_id is not None:
                raise ValueError("1C employee already linked to another Telegram account")
            account = await self._session.scalar(
                select(Employee)
                .where(Employee.telegram_id == telegram_id)
                .execution_options(populate_existing=True)
            )
            if account is None:
                employee.telegram_id = telegram_id
                return employee
            if account.one_c_id is not None:
                raise ValueError("Telegram account already linked to another 1C employee")
            name = employee.one_c_name
            contact_url = employee.telegram_contact_url
            await self._session.delete(employee)
            await self._session.flush()
            account.one_c_id = external_id
            account.one_c_name = name
            if account.telegram_contact_url is None:
                account.telegram_contact_url = contact_url
            return account

    async def get_page(self, offset: int, limit: int) -> tuple[list[Employee], int]:
        available = Employee.one_c_id.is_not(None)
        result = await self._session.scalars(
            select(Employee)
            .where(available)
            .order_by(Employee.one_c_id)
            .offset(offset)
            .limit(limit)
            .execution_options(populate_existing=True)
        )
        total = await self._session.execute(select(func.count()).select_from(Employee).where(available))
        return list(result), total.scalar_one()

    @asynccontextmanager
    async def _write(self, *, exclusive: bool = False) -> AsyncIterator[None]:
        lock = (
            "LOCK TABLE employees IN EXCLUSIVE MODE"
            if exclusive
            else "LOCK TABLE employees IN ROW EXCLUSIVE MODE"
        )
        try:
            await self._session.execute(text(lock))
            yield
            await self._session.commit()
        except BaseException:
            await self._session.rollback()
            raise
