import logging
import os
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings

logger = logging.getLogger("studiobj.database")
Base = declarative_base()

# Conexión exclusiva a AWS RDS PostgreSQL (sin fallback a SQLite/.db local)
def create_configured_engine():
    connect_args = {}

    if settings.DB_HOST and settings.DB_PASSWORD:
        db_url = URL.create(
            drivername="postgresql+psycopg",
            username=settings.DB_USER,
            password=settings.DB_PASSWORD,
            host=settings.DB_HOST,
            port=settings.DB_PORT,
            database=settings.DB_NAME,
            query={"sslmode": "require"}
        )
        connect_args["options"] = f"-csearch_path={settings.DB_SCHEMA},public"
    elif settings.DATABASE_URL.startswith("postgresql"):
        db_url = settings.DATABASE_URL
        connect_args["options"] = f"-csearch_path={settings.DB_SCHEMA},public"
    else:
        raise RuntimeError("Configuración inválida: solo se permite conexión PostgreSQL hacia AWS RDS (no SQLite/.db).")

    eng = create_engine(
        db_url,
        echo=False,
        pool_pre_ping=True,
        connect_args=connect_args
    )
    with eng.connect() as conn:
        pass
    logger.info(f"Conexión exitosa a base de datos PostgreSQL: {settings.DB_HOST}")
    return eng

engine = create_configured_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
