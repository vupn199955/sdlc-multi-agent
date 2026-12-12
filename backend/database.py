from functools import lru_cache

from sqlalchemy import create_engine

from settings import database_url


@lru_cache
def project_engine():
    return create_engine(
        database_url(),
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
        hide_parameters=True,
    )
