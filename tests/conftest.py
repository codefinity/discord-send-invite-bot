import pytest

from tests.fakes import FakeClock, FakePlatform, FakeRepository, FakeRoles


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def platform(clock) -> FakePlatform:
    return FakePlatform(clock)


@pytest.fixture
def repository() -> FakeRepository:
    return FakeRepository()


@pytest.fixture
def roles() -> FakeRoles:
    return FakeRoles()
