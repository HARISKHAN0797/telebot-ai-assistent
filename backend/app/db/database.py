"""
Database connection and session management
"""

import os
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

# Get absolute path for database directory
backend_dir = os.path.dirname(os.path.abspath(__file__))
database_dir = os.path.join(os.path.dirname(backend_dir), "database")
os.makedirs(database_dir, exist_ok=True)

# SQLite database URL (absolute path)
# Can be overridden via DATABASE_URL environment variable for testing
SQLALCHEMY_DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{os.path.join(database_dir, 'telebot.db')}"
)

# Create engine - check_same_thread is SQLite-specific; other drivers
# (e.g. Postgres on Render) must not receive it.
_connect_args = (
    {"check_same_thread": False}
    if SQLALCHEMY_DATABASE_URL.startswith("sqlite")
    else {}
)
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args=_connect_args,
)

# Create SessionLocal class
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Create Base class for models
Base = declarative_base()


def get_db():
    """Dependency to get database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def reset_database(new_url: str = None):
    """
    Reset database configuration for testing.
    This allows tests to use isolated databases.

    Args:
        new_url: New database URL (optional, uses current DATABASE_URL if not provided)
    """
    global SQLALCHEMY_DATABASE_URL, engine, SessionLocal

    if new_url:
        SQLALCHEMY_DATABASE_URL = new_url
        os.environ["DATABASE_URL"] = new_url
    else:
        SQLALCHEMY_DATABASE_URL = os.getenv(
            "DATABASE_URL",
            f"sqlite:///{os.path.join(database_dir, 'telebot.db')}"
        )

    # Dispose old engine
    if engine:
        engine.dispose()

    # Create new engine
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        connect_args={"check_same_thread": False}
    )

    # Create new SessionLocal
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
