from collections.abc import AsyncIterator
from secrets import compare_digest

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from config import AuthSettings, InviteSettings
from repositories.bans import BanRepository
from repositories.employee_cache import EmployeeCacheRepository
from repositories.employees import EmployeeRepository
from repositories.health import HealthRepository
from repositories.invites import InviteRepository
from repositories.one_c_employees import OneCEmployeeRepository
from repositories.support_requests import SupportRequestRepository
from repositories.tickets import TicketRepository
from repositories.users import UserRepository
from services.auth import AuthService
from services.bans import BanService
from services.confluence import ConfluenceService
from services.employees import EmployeeService
from services.github import GithubService
from services.health import HealthService
from services.invites import InviteService
from services.one_c_employees import OneCEmployeeService
from services.rag import RagOriginals, RagService
from services.support_requests import SupportRequestService
from services.technical_analytics import TechnicalAnalyticsService
from services.ticket_service import TicketService

bearer_scheme = HTTPBearer(scheme_name="UserJWT", bearerFormat="JWT", auto_error=False)
bot_token_scheme = APIKeyHeader(name="X-Bot-Token", scheme_name="BotToken", auto_error=False)
one_c_token_scheme = APIKeyHeader(name="X-1C-Token", scheme_name="OneCToken", auto_error=False)


async def get_async_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessions() as session:
        yield session


def get_auth_settings(request: Request) -> AuthSettings:
    return request.app.state.auth_settings


def get_auth_service(
    session: AsyncSession = Depends(get_async_session),
    settings: AuthSettings = Depends(get_auth_settings),
) -> AuthService:
    return AuthService(UserRepository(session), settings)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    service: AuthService = Depends(get_auth_service),
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Bearer token required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return await service.get_current_user(credentials.credentials)
    except PermissionError as error:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error


def get_health_service(session: AsyncSession = Depends(get_async_session)) -> HealthService:
    return HealthService(HealthRepository(session))


def get_one_c_employee_service(
    session: AsyncSession = Depends(get_async_session),
) -> OneCEmployeeService:
    return OneCEmployeeService(OneCEmployeeRepository(session))


async def authorize_one_c_exchange(
    request: Request,
    token: str | None = Depends(one_c_token_scheme),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    service: AuthService = Depends(get_auth_service),
) -> None:
    expected = request.app.state.one_c_settings.one_c_api_token
    if credentials is not None:
        await get_current_user(credentials, service)
        return
    if token and expected and compare_digest(token.encode(), expected.get_secret_value().encode()):
        return
    raise HTTPException(
        status_code=401, detail="Invalid or missing exchange credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_technical_analytics_service(request: Request) -> TechnicalAnalyticsService:
    return TechnicalAnalyticsService(request.app.state.prometheus)


def get_redis(request: Request) -> Redis:
    return request.app.state.redis


def get_ban_service(redis: Redis = Depends(get_redis)) -> BanService:
    return BanService(BanRepository(redis))


def get_employee_service(
    session: AsyncSession = Depends(get_async_session),
    redis: Redis = Depends(get_redis),
    bans: BanService = Depends(get_ban_service),
) -> EmployeeService:
    return EmployeeService(EmployeeRepository(session), EmployeeCacheRepository(redis), bans)


def get_ticket_service(
    session: AsyncSession = Depends(get_async_session),
) -> TicketService:
    return TicketService(TicketRepository(session))


def get_support_request_service(
    session: AsyncSession = Depends(get_async_session),
) -> SupportRequestService:
    return SupportRequestService(SupportRequestRepository(session), TicketRepository(session))


def get_invite_settings(request: Request) -> InviteSettings:
    return request.app.state.invite_settings


def require_bot_token(
    token: str | None = Depends(bot_token_scheme),
    settings: InviteSettings = Depends(get_invite_settings),
) -> None:
    if (
        token is None
        or settings.bot_api_token is None
        or not compare_digest(
            token.encode("utf-8"),
            settings.bot_api_token.get_secret_value().encode("utf-8"),
        )
    ):
        raise HTTPException(status_code=401, detail="Invalid or missing bot token")


def get_rag_originals(request: Request) -> RagOriginals:
    return request.app.state.rag_originals


def get_rag_service(request: Request) -> RagService:
    if request.app.state.rag_service is None:
        raise HTTPException(status_code=503, detail="Embedding provider is not configured")
    return request.app.state.rag_service


def get_github_service(request: Request) -> GithubService:
    if request.app.state.github_service is None:
        raise HTTPException(status_code=503, detail="GitHub RAG sync is not configured")
    return request.app.state.github_service


def get_invite_service(
    session: AsyncSession = Depends(get_async_session),
    settings: InviteSettings = Depends(get_invite_settings),
) -> InviteService:
    return InviteService(InviteRepository(session), settings)


def get_confluence_service(request: Request) -> ConfluenceService:
    return request.app.state.confluence_service
