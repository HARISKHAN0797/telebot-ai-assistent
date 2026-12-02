"""
Database models for TeleBot
"""

from sqlalchemy import Column, String, DateTime, Text, Integer, ForeignKey, Boolean, UniqueConstraint
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.database import Base


class Workspace(Base):
    """
    Workspace model for managing persistent Git working directories
    """
    __tablename__ = "workspaces"

    id = Column(Integer, primary_key=True, index=True)
    repository_url = Column(String(500), unique=True, nullable=False, index=True)
    workspace_path = Column(String(500), nullable=False)  # Local filesystem path
    active_branch = Column(String(100), nullable=False, default="main")
    last_synced_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    is_locked = Column(Boolean, default=False, nullable=False)  # Prevent concurrent operations
    locked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationship to commits
    commits = relationship("Commit", back_populates="workspace", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Workspace(repository_url='{self.repository_url}', path='{self.workspace_path}', locked={self.is_locked})>"


class Commit(Base):
    """
    Commit model for storing Git commit records
    """
    __tablename__ = "commits"

    id = Column(Integer, primary_key=True, index=True)
    commit_id = Column(String(100), unique=True, index=True, nullable=False)
    git_sha = Column(String(100), nullable=False, index=True)  # Real Git commit SHA
    repository_url = Column(String(500), nullable=False, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=True)
    change_request = Column(Text, nullable=False)
    target_files = Column(Text, nullable=False)  # JSON array of file paths
    risk_level = Column(String(20), nullable=False)
    preview = Column(Text, nullable=True)
    validation_status = Column(String(20), nullable=False)
    status = Column(String(20), nullable=False, default="COMMITTED")  # COMMITTED, PUSHED, ROLLED_BACK
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    pushed_at = Column(DateTime, nullable=True)
    branch = Column(String(100), nullable=False)

    # Relationship to workspace
    workspace = relationship("Workspace", back_populates="commits")
    # Relationship to rollbacks
    rollbacks = relationship("Rollback", back_populates="original_commit", cascade="all, delete-orphan")

    # Unique constraint to prevent duplicate commits for same repo + branch + change
    __table_args__ = (
        UniqueConstraint('repository_url', 'branch', 'change_request', name='uq_repo_branch_change'),
    )

    def __repr__(self):
        return f"<Commit(commit_id='{self.commit_id}', git_sha='{self.git_sha}', status='{self.status}')>"


class Rollback(Base):
    """
    Rollback model for storing Git rollback records
    """
    __tablename__ = "rollbacks"

    id = Column(Integer, primary_key=True, index=True)
    rollback_commit_id = Column(String(100), unique=True, index=True, nullable=False)
    git_sha = Column(String(100), nullable=False, index=True)  # Real Git revert commit SHA
    original_commit_id = Column(String(100), ForeignKey("commits.commit_id"), nullable=False)
    repository_url = Column(String(500), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    status = Column(String(20), nullable=False, default="ROLLED_BACK")  # ROLLED_BACK, PUSHED
    branch = Column(String(100), nullable=False)

    # Relationship to original commit
    original_commit = relationship("Commit", back_populates="rollbacks")

    def __repr__(self):
        return f"<Rollback(rollback_commit_id='{self.rollback_commit_id}', git_sha='{self.git_sha}')>"


class GitHubCredential(Base):
    """
    Stores a GitHub App user access token for a TELEBOT browser session.
    access_token_encrypted holds a Fernet-encrypted token - plaintext
    tokens are never persisted.
    """
    __tablename__ = "github_credentials"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(100), unique=True, nullable=False, index=True)
    github_user_id = Column(Integer, nullable=False)
    github_login = Column(String(100), nullable=False)
    access_token_encrypted = Column(Text, nullable=False)
    token_type = Column(String(50), nullable=True)
    scope = Column(String(200), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    last_used_at = Column(DateTime, nullable=True)
    revoked = Column(Boolean, default=False, nullable=False)
    # GitHub App user tokens expire (~8h). NULL = unknown/legacy credential.
    expires_at = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<GitHubCredential(login='{self.github_login}', session='{self.session_id[:8]}...')>"


class GitHubOAuthState(Base):
    """
    Short-lived OAuth state for the GitHub App user authorization flow.
    Single-use, expires quickly, bound to a TELEBOT session and repo.
    """
    __tablename__ = "github_oauth_states"

    state = Column(String(128), primary_key=True)
    session_id = Column(String(100), nullable=False, index=True)
    repo_url = Column(String(500), nullable=False)
    code_verifier = Column(String(200), nullable=True)  # PKCE verifier
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False, nullable=False)

    def __repr__(self):
        return f"<GitHubOAuthState(state='{self.state[:8]}...', repo='{self.repo_url}')>"


class User(Base):
    """
    TELEBOT user identity, keyed by the anonymous session cookie id.
    Roles: USER (default) / ADMIN. ADMIN is only ever assigned server-side
    via the TELEBOT_ADMIN_SESSION_IDS env allowlist - never via API input.
    """
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(100), unique=True, nullable=False, index=True)
    role = Column(String(20), nullable=False, default="USER")
    display_name = Column(String(200), nullable=True)
    disabled = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_seen_at = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<User(session='{self.session_id[:8]}...', role='{self.role}')>"


class ActivityEvent(Base):
    """
    Central persistent activity/audit log. One row per operation event.
    operation_id groups related events into a single workflow.
    NEVER store secrets, tokens, OAuth codes, or source-code contents here.
    """
    __tablename__ = "activity_events"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String(64), unique=True, index=True, nullable=False)
    operation_id = Column(String(64), index=True, nullable=False)
    session_id = Column(String(100), index=True, nullable=True)
    actor = Column(String(200), nullable=True)          # e.g. 'telegram:12345' or github login
    category = Column(String(50), nullable=False, index=True)   # github|repository|ai|security|validation|version_control|telegram|system
    event_type = Column(String(80), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="info", index=True)  # success|failure|running|pending|info
    description = Column(Text, nullable=False)
    repository_url = Column(String(500), nullable=True, index=True)
    repository_name = Column(String(200), nullable=True)
    branch = Column(String(100), nullable=True)
    duration_ms = Column(Integer, nullable=True)
    error = Column(Text, nullable=True)                 # safe error summary only
    related_id = Column(String(100), nullable=True)     # commit_id / rollback_id / etc.
    metadata_json = Column(Text, nullable=True)         # small safe JSON context
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint('operation_id', 'event_type', 'session_id', name='uq_op_event_session'),
    )

    def __repr__(self):
        return f"<ActivityEvent({self.category}/{self.event_type} {self.status})>"


class AdminAuditEvent(Base):
    """Administrative action audit trail (role changes, revocations, etc.)."""
    __tablename__ = "admin_audit_events"

    id = Column(Integer, primary_key=True, index=True)
    admin_session_id = Column(String(100), nullable=False, index=True)
    action = Column(String(100), nullable=False)
    target = Column(String(200), nullable=True)
    details = Column(Text, nullable=True)   # safe JSON, no secrets
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class ModificationRecord(Base):
    """Explicit approval-workflow record for AI-generated modifications.
    Session-scoped; additive table (create_all, no destructive migration)."""
    __tablename__ = "modification_records"

    id = Column(Integer, primary_key=True, index=True)
    record_id = Column(String(40), unique=True, nullable=False, index=True)
    session_id = Column(String(100), nullable=False, index=True)
    repository_url = Column(String(500), nullable=True)
    repository_name = Column(String(200), nullable=True)
    change_request = Column(Text, nullable=True)
    provider = Column(String(50), nullable=True)
    model = Column(String(120), nullable=True)
    risk_level = Column(String(20), nullable=True)
    status = Column(String(20), nullable=False, default="pending", index=True)  # pending|approved|rejected|committing|committed
    decision_reason = Column(Text, nullable=True)
    decided_at = Column(DateTime, nullable=True)
    commit_sha = Column(String(100), nullable=True)
    # Hard approval-gate fields (additive columns; migrated via ALTER TABLE)
    diff_hash = Column(String(64), nullable=True)          # sha256 of approved preview payload
    target_files_json = Column(Text, nullable=True)        # JSON list of approved target files
    branch = Column(String(200), nullable=True)            # approved branch (repo default resolved server-side)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
