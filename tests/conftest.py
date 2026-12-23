import pytest

from legacy.run import connect


@pytest.fixture(scope="module")
def conn():
    with connect() as c:
        yield c
