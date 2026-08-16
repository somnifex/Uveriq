import pytest

from uveriq.db import IntegrationDatabaseTargetError, validate_integration_database_target


def test_accepts_explicit_project_database_target() -> None:
    validate_integration_database_target(
        "postgresql+psycopg://user:secret@postgres:5432/uveriq",
        declared_host="postgres",
        declared_database="uveriq",
    )


@pytest.mark.parametrize(
    ("database_url", "declared_host", "declared_database"),
    [
        ("postgresql+psycopg://user:secret@host.docker.internal/uveriq", "postgres", "uveriq"),
        ("postgresql+psycopg://user:secret@postgres/unrelated", "postgres", "uveriq"),
        ("sqlite:///test.db", "postgres", "uveriq"),
        ("postgresql+psycopg://user:secret@postgres/uveriq", "", "uveriq"),
    ],
)
def test_rejects_undeclared_or_non_project_target(
    database_url: str,
    declared_host: str,
    declared_database: str,
) -> None:
    with pytest.raises(IntegrationDatabaseTargetError):
        validate_integration_database_target(
            database_url,
            declared_host=declared_host,
            declared_database=declared_database,
        )
