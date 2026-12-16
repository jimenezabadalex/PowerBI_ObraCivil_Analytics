"""Base declarativa ORM y convenciones de nombres para migraciones Alembic."""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Convención explícita para que todas las restricciones tengan nombres
# deterministas y reversibles en migraciones de MySQL con Alembic.
CONVENCION_NOMBRES = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Clase base para los modelos ORM de la V2."""

    metadata = MetaData(naming_convention=CONVENCION_NOMBRES)
