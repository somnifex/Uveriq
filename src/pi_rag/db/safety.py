from sqlalchemy.engine import make_url


class IntegrationDatabaseTargetError(ValueError):
    pass


def validate_integration_database_target(
    database_url: str,
    *,
    declared_host: str,
    declared_database: str,
) -> None:
    if not declared_host or not declared_database:
        raise IntegrationDatabaseTargetError(
            "Integration database host and database must be declared explicitly."
        )

    try:
        target = make_url(database_url)
    except Exception as error:
        raise IntegrationDatabaseTargetError("Integration database URL is invalid.") from error

    if not target.drivername.startswith("postgresql"):
        raise IntegrationDatabaseTargetError("Integration migrations require PostgreSQL.")

    if target.host != declared_host or target.database != declared_database:
        raise IntegrationDatabaseTargetError(
            "Integration database target does not match the declared project database."
        )
