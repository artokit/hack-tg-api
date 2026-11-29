from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import Uuid, any_, bindparam, func, select, text, update
from sqlalchemy.dialects.postgresql import ARRAY, insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Employee


class OneCEmployeeRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_by_id(self, external_id: UUID) -> Employee | None:
        return await self._session.scalar(
            select(Employee)
            .where(Employee.one_c_id == external_id)
            .execution_options(populate_existing=True)
        )

    async def create(self, external_id: UUID, name: str) -> Employee | None:
        statement = (
            insert(Employee)
            .values(one_c_id=external_id, one_c_name=name)
            .on_conflict_do_nothing(index_elements=[Employee.one_c_id])
            .returning(Employee)
        )
        async with self._write(exclusive=True):
            if await self.get_by_id(external_id) is not None:
                return None
            employee = await self._session.get(Employee, external_id, populate_existing=True)
            if employee is not None and employee.one_c_id is None:
                employee.one_c_id = external_id
                employee.one_c_name = name
                return employee
            return await self._session.scalar(statement)

    async def update_name(self, external_id: UUID, name: str) -> Employee | None:
        statement = (
            update(Employee)
            .where(Employee.one_c_id == external_id)
            .values(one_c_name=name)
            .returning(Employee)
            .execution_options(populate_existing=True)
        )
        async with self._write():
            return await self._session.scalar(statement)

    async def import_file(self, rows: list[tuple[UUID, str]]) -> tuple[int, int, int]:
        names = dict(rows)
        if len(names) != len(rows):
            raise ValueError("Duplicate 1C employee ID")
        async with self._write(exclusive=True):
            query = select(Employee.one_c_id, Employee.one_c_name).where(
                Employee.one_c_id == any_(bindparam("ids", type_=ARRAY(Uuid())))
            )
            existing = dict((await self._session.execute(query, {"ids": list(names)})).all())
            unmatched = names.keys() - existing.keys()
            linked_ids: set[UUID] = set()
            if unmatched:
                project_records = await self._session.scalars(
                    select(Employee).where(
                        Employee.id == any_(bindparam("project_ids", type_=ARRAY(Uuid()))),
                        Employee.one_c_id.is_(None),
                    ),
                    {"project_ids": list(unmatched)},
                )
                for employee in project_records:
                    employee.one_c_id = employee.id
                    employee.one_c_name = names[employee.id]
                    linked_ids.add(employee.id)
            changed = [
                {"one_c_id": external_id, "one_c_name": name}
                for external_id, name in rows
                if external_id not in linked_ids and existing.get(external_id) != name
            ]
            if changed:
                statement = insert(Employee.__table__)
                await self._session.execute(
                    statement.on_conflict_do_update(
                        index_elements=[Employee.one_c_id],
                        set_={"one_c_name": statement.excluded.one_c_name},
                    ),
                    changed,
                )
            created = len(unmatched) - len(linked_ids)
            updated = len(changed) - created + len(linked_ids)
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
            await self._session.delete(employee)
            await self._session.flush()
            account.one_c_id = external_id
            account.one_c_name = name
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
