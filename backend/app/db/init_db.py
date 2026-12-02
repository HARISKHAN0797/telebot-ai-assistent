"""
Database initialization script
"""

from app.db.database import engine, Base
from app.db.models import Workspace, Commit, Rollback


def init_db():
    """Initialize database tables"""
    Base.metadata.create_all(bind=engine)
    print("Database initialized successfully")
    print("Created tables: workspaces, commits, rollbacks")


if __name__ == "__main__":
    init_db()
