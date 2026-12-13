import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    # Entering the context manager runs FastAPI's lifespan startup (the
    # capacity-factor model training), which a bare TestClient(app) skips.
    with TestClient(app) as test_client:
        yield test_client
