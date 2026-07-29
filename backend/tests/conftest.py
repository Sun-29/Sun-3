"""Pytest fixtures and configuration for backend tests."""

import uuid
from datetime import datetime, timezone
from typing import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Customer, DevelopmentItem, User
from app.models.development_item import DevelopmentStatus
from app.models.user import UserRole

# ============ Database fixtures ============


@pytest.fixture
async def test_engine():
    """Create an engine isolated in a dedicated PostgreSQL test schema."""
    admin_engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async with admin_engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA IF EXISTS test_suite CASCADE"))
        await conn.execute(text("CREATE SCHEMA test_suite"))
    await admin_engine.dispose()

    engine = create_async_engine(
        settings.DATABASE_URL,
        echo=False,
        connect_args={"server_settings": {"search_path": "test_suite"}},
    )
    yield engine
    await engine.dispose()

    cleanup_engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async with cleanup_engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA IF EXISTS test_suite CASCADE"))
    await cleanup_engine.dispose()


@pytest.fixture
async def create_tables(test_engine):
    """Create all tables inside the isolated test schema."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest.fixture
async def db_session(test_engine, create_tables) -> AsyncGenerator[AsyncSession, None]:
    """Provide an isolated database session for one test."""
    async_session = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with async_session() as session:
        yield session
        await session.rollback()


# ============ HTTP client fixtures ============


@pytest.fixture
async def async_client() -> AsyncClient:
    """Provide an async HTTP client for testing (no DB)."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
async def client_with_db(db_session) -> AsyncGenerator[AsyncClient, None]:
    """Provide an async HTTP client with DB override."""
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


# ============ User fixtures ============


async def _create_test_user(
    db: AsyncSession,
    username: str = "testuser",
    role: UserRole = UserRole.ADMIN,
    is_active: bool = True,
    password: str = "testpass123",
) -> tuple[User, str]:
    """Helper to create a test user. Returns (user, password)."""
    user = User(
        id=uuid.uuid4(),
        username=username.lower(),
        display_name=f"Test {username}",
        password_hash=hash_password(password),
        role=role,
        is_active=is_active,
    )
    db.add(user)
    await db.flush()
    return user, password


@pytest.fixture
async def admin_user(db_session) -> tuple[User, str]:
    """Create an ADMIN test user."""
    return await _create_test_user(db_session, "testadmin", UserRole.ADMIN)


@pytest.fixture
async def business_user(db_session) -> tuple[User, str]:
    """Create a BUSINESS test user."""
    return await _create_test_user(db_session, "testbiz", UserRole.BUSINESS)


@pytest.fixture
async def inactive_user(db_session) -> tuple[User, str]:
    """Create an inactive user."""
    return await _create_test_user(db_session, "inactive", UserRole.BUSINESS, is_active=False)


# ============ Customer fixtures ============


@pytest.fixture
async def test_customer(db_session, admin_user) -> Customer:
    """Create a test customer owned by admin."""
    admin, _ = admin_user
    customer = Customer(
        id=uuid.uuid4(),
        customer_code="TESTCUST",
        name="Test Customer Ltd",
        short_name="TCL",
        country_region="USA",
        contact_name="John Doe",
        contact_email="john@testcust.com",
        contact_phone="+1-555-0100",
        communication_notes="Test notes",
        owner_user_id=admin.id,
        is_active=True,
        created_by=admin.id,
    )
    db_session.add(customer)
    await db_session.flush()
    return customer


@pytest.fixture
async def test_development_item(db_session, test_customer, admin_user) -> DevelopmentItem:
    """Create a test development item."""
    admin, _ = admin_user
    item = DevelopmentItem(
        id=uuid.uuid4(),
        customer_id=test_customer.id,
        internal_style_no="DEV-001",
        customer_style_no="CUST-STYLE-001",
        product_name="Test Pump",
        product_category="Pumps",
        season="2026SS",
        color_description="Black/White",
        sample_quantity=2,
        requirements_summary="Test requirements",
        source_received_at=datetime.now(timezone.utc),
        target_date=datetime(2026, 12, 31, tzinfo=timezone.utc),
        owner_user_id=admin.id,
        status=DevelopmentStatus.DRAFT,
        created_by=admin.id,
    )
    db_session.add(item)
    await db_session.flush()
    return item


@pytest.fixture
async def management_user(db_session) -> tuple[User, str]:
    """Create a MANAGEMENT test user."""
    return await _create_test_user(db_session, "testmgr", UserRole.MANAGEMENT)


@pytest.fixture
async def cutting_user(db_session) -> tuple[User, str]:
    """Create a CUTTING test user."""
    return await _create_test_user(db_session, "testcut", UserRole.CUTTING)
