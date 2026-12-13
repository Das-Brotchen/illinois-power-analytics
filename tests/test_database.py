import pytest

from app.database import validate_database_url


def test_validate_database_url_allows_real_credentials():
    url = "postgresql+psycopg2://cybergis:a1b2c3@localhost:5432/cybergis"
    assert validate_database_url(url) == url


def test_validate_database_url_allows_missing_url():
    assert validate_database_url(None) is None
    assert validate_database_url("") is None


@pytest.mark.parametrize(
    "credential", ["USER", "PASSWORD", "USE_A_LONG_RANDOM_PASSWORD", "CHANGE_ME"]
)
def test_validate_database_url_rejects_example_credentials(credential):
    url = f"postgresql+psycopg2://{credential}:{credential}@localhost/db"
    with pytest.raises(RuntimeError, match="example credentials"):
        validate_database_url(url)
