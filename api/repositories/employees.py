from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Employee


class EmployeeRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_by_id(
        self, employee_id: UUID, *, refresh: bool = False, for_update: bool = False
    ) -> Employee | None:
        return await self._session.get(
            Employee, employee_id,
            populate_existing=refresh or for_update,
            with_for_update=for_update,
        )

    async def get_by_telegram_id(
        self, telegram_id: int, *, for_update: bool = False
    ) -> Employee | None:
        query = select(Employee).where(Employee.telegram_id == telegram_id)
        if for_update:
            query = query.with_for_update().execution_options(populate_existing=True)
        return await self._session.scalar(query)

    async def get_all(
        self, offset: int, limit: int, include_unlinked: bool = False
    ) -> list[Employee]:
        query = select(Employee)
        if not include_unlinked:
            query = query.where(Employee.telegram_id.is_not(None))
        result = await self._session.scalars(
            query.order_by(Employee.created_at, Employee.id).offset(offset).limit(limit)
        )
        return list(result)

    async def count(self, include_unlinked: bool = False) -> int:
        query = select(func.count()).select_from(Employee)
        if not include_unlinked:
            query = query.where(Employee.telegram_id.is_not(None))
        return (await self._session.execute(query)).scalar_one()

    async def delete(self, employee: Employee) -> None:
        await self._session.delete(employee)
        try:
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise

    async def update_details(
        self, employee: Employee, changes: dict[str, str | None]
    ) -> Employee:
        if "first_name" in changes:
            employee.first_name = changes["first_name"]
        if "last_name" in changes:
            employee.last_name = changes["last_name"]
        if "one_c_name" in changes:
            employee.one_c_name = changes["one_c_name"]
        if "telegram_contact_url" in changes:
            employee.telegram_contact_url = changes["telegram_contact_url"]
        try:
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        await self._session.refresh(employee)
        return employee

    async def update_from_telegram(
        self,
        employee: Employee,
        username: str | None,
        first_name: str | None,
        last_name: str | None,
        *,
        include_names: bool = True,
    ) -> Employee:
        employee.username = username
        if include_names:
            employee.first_name = first_name
            employee.last_name = last_name
            employee.is_parsed = True
        try:
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        await self._session.refresh(employee)
        return employee

    async def create(
        self,
        telegram_id: int | None,
        first_name: str | None,
        last_name: str | None,
        username: str | None = None,
    ) -> Employee:
        employee = self.add(telegram_id, first_name, last_name, username)
        try:
            await self._session.commit()
        except IntegrityError as error:
            await self._session.rollback()
            if telegram_id is not None and await self.get_by_telegram_id(telegram_id) is not None:
                raise ValueError("Employee already exists") from error
            raise
        await self._session.refresh(employee)
        return employee

    def add(
        self,
        telegram_id: int | None,
        first_name: str | None,
        last_name: str | None,
        username: str | None,
        is_parsed: bool = False,
    ) -> Employee:
        employee = Employee(
            telegram_id=telegram_id,
            first_name=first_name,
            last_name=last_name,
            username=username,
            is_parsed=is_parsed,
        )
        self._session.add(employee)
        return employee
