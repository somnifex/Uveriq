import pytest

from pi_rag.db import IntegrationDatabaseTargetError, validate_integration_database_target


def test_accepts_explicit_project_database_target() -> None:
    validate_integration_database_target(
        "postgresql+psycopg://user:secret@postgres:5432/pi_rag",
        declared_host="postgres",
        declared_database="pi_rag",
    )


@pytest.mark.parametrize(
    ("database_url", "declared_host", "declared_database"),
    [
        ("postgresql+psycopg://user:secret@host.docker.internal/pi_rag", "postgres", "pi_rag"),
        ("postgresql+psycopg://user:secret@postgres/unrelated", "postgres", "pi_rag"),
        ("sqlite:///test.db", "postgres", "pi_rag"),
        ("postgresql+psycopg://user:secret@postgres/pi_rag", "", "pi_rag"),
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
