# TeleBot Real Git Commit and Rollback System

## Overview

The TeleBot commit and rollback engine has been upgraded from a mock in-memory system to a **real Git-based implementation**. This system performs actual Git operations including cloning repositories, creating commits, pushing to GitHub, and rolling back changes using Git revert.

## Key Changes

### Phase 1: Git Integration
- **GitPython Library**: Added GitPython for Git operations
- **Temporary Working Directories**: Each operation uses a safe temporary directory
- **Repository Cloning**: Actual Git clone operations for each repository
- **File Operations**: Real file reading and writing in cloned repositories

### Phase 2: Real Commits
- **Git Staging**: Actual `git add` operations
- **Git Commits**: Real `git commit` with generated commit messages
- **SHA Recording**: Stores real Git commit SHA (40-character hash)
- **Push Operations**: Optional GitHub push with explicit user approval
- **Error Handling**: Comprehensive Git error handling with meaningful messages

### Phase 3: Real Rollback
- **Git Revert**: Uses `git revert` to safely undo commits
- **Commit Verification**: Verifies target commit exists in repository
- **No Force-Push**: Never performs destructive force-push operations
- **Rollback SHA**: Records the rollback commit's Git SHA

### Phase 4: Database Persistence
- **SQLAlchemy Models**: `Commit` and `Rollback` database models
- **SQLite Storage**: Commits persist across backend restarts
- **Relationship Tracking**: Links rollbacks to original commits
- **Audit Trail**: Complete history of all Git operations

### Phase 5: Safety Features
- **Validation Gates**: Rejects commits with FAILED validation status
- **URL Validation**: Validates GitHub repository URLs before operations
- **Token Protection**: GitHub tokens used for authentication, never logged
- **Explicit Approval**: Push to GitHub requires explicit `push_to_github=true`
- **Safe Defaults**: Push is disabled by default for safety

### Phase 6: Testing
- **Unit Tests**: Comprehensive tests for all commit operations
- **Integration Tests**: Tests with temporary Git repositories
- **Edge Cases**: Tests for invalid commits, failed validation, persistence
- **No Public Repo Testing**: Tests use local temporary repositories only

## Installation

### 1. Install Dependencies

```bash
cd backend
pip install -r requirements.txt
```

New dependencies:
- `gitpython>=3.1.40` - Git operations
- `tempfile>=0.0.0` - Temporary directory management (built-in)

### 2. Initialize Database

```bash
cd backend
python -m app.db.init_db
```

This creates the `commits` and `rollbacks` tables in SQLite.

### 3. Configure Environment

Copy `.env.example` to `.env` and configure:

```bash
cp .env.example .env
```

Required for Git push operations:
```env
GITHUB_TOKEN=your_github_token_here
```

Get a token from: https://github.com/settings/tokens
Required scopes: `repo` (or `public_repo` for public repos only)

### 4. Install Git (if not already installed)

- **Windows**: https://git-scm.com/download/win
- **macOS**: `brew install git` or use Xcode Command Line Tools
- **Linux**: `sudo apt-get install git` or `sudo yum install git`

Verify installation:
```bash
git --version
```

## API Changes

### Create Commit

**Endpoint**: `POST /commit/create`

**Request Body**:
```json
{
  "repository_url": "https://github.com/owner/repo",
  "change_request": "Add email validation",
  "target_files": ["auth.py", "user.py"],
  "risk_level": "Medium",
  "preview": "{\"auth.py\": \"new content\", \"user.py\": \"new content\"}",
  "validation_status": "READY",
  "push_to_github": false
}
```

**Response**:
```json
{
  "success": true,
  "commit_id": "commit_20250130123456_abc12345",
  "git_sha": "a1b2c3d4e5f6... (40-character SHA)",
  "timestamp": "2025-01-30T12:34:56",
  "status": "COMMITTED",
  "branch": "main",
  "message": "Commit 'commit_...' created successfully (Git SHA: a1b2c3...)",
  "pushed": false
}
```

**Status Values**:
- `COMMITTED` - Local commit created, not pushed
- `PUSHED` - Commit pushed to GitHub
- `ROLLED_BACK` - Commit has been rolled back

### Get Commit History

**Endpoint**: `GET /commit/history`

**Response**:
```json
{
  "success": true,
  "commits": [
    {
      "commit_id": "commit_20250130123456_abc12345",
      "git_sha": "a1b2c3d4e5f6...",
      "timestamp": "2025-01-30T12:34:56",
      "repository_url": "https://github.com/owner/repo",
      "change_request": "Add email validation",
      "target_files": ["auth.py", "user.py"],
      "risk_level": "Medium",
      "validation_status": "READY",
      "status": "COMMITTED",
      "branch": "main",
      "pushed_at": null
    }
  ],
  "total_count": 1
}
```

### Rollback Commit

**Endpoint**: `POST /commit/rollback`

**Request Body**:
```json
{
  "commit_id": "commit_20250130123456_abc12345",
  "push_to_github": false
}
```

**Response**:
```json
{
  "success": true,
  "rollback_commit_id": "commit_20250130123567_def67890",
  "git_sha": "f6e5d4c3b2a1...",
  "original_commit_id": "commit_20250130123456_abc12345",
  "original_git_sha": "a1b2c3d4e5f6...",
  "timestamp": "2025-01-30T12:35:67",
  "status": "ROLLED_BACK",
  "branch": "main",
  "message": "Successfully rolled back to commit commit_... (Git SHA: f6e5d...)",
  "pushed": false
}
```

## Frontend Changes

### API Client Updates

The frontend API client now supports the new `push_to_github` parameter:

```javascript
// Create commit (local only, default)
await api.createCommit(
  repositoryUrl,
  changeRequest,
  targetFiles,
  riskLevel,
  preview,
  validationStatus,
  false // push_to_github
);

// Create commit and push to GitHub
await api.createCommit(
  repositoryUrl,
  changeRequest,
  targetFiles,
  riskLevel,
  preview,
  validationStatus,
  true // push_to_github
);

// Rollback (local only, default)
await api.rollbackCommit(commitId, false);

// Rollback and push to GitHub
await api.rollbackCommit(commitId, true);
```

### UI Updates

- **CommitHistoryCard**: Now displays Git SHA (first 8 characters)
- **RollbackCard**: Shows both rollback and original Git SHAs
- **Status Indicators**: Added `PUSHED` status (blue) in addition to `COMMITTED` (green)

## Safety Features

### 1. Validation Gates

The system rejects commits with `validation_status: "FAILED"`:

```python
if validation_status == "FAILED":
    raise ValueError("Cannot commit changes with FAILED validation status")
```

### 2. Explicit Push Approval

Push to GitHub is **disabled by default**. Requires explicit `push_to_github: true`:

```python
# Safe default - local commit only
CommitService.create_commit(..., push_to_github=False)

# Requires explicit approval for push
CommitService.create_commit(..., push_to_github=True)
```

### 3. Repository URL Validation

Validates GitHub URL format before operations:

```python
owner, repo = GitHubService.extract_owner_repo_from_url(repository_url)
```

### 4. Commit Verification

Rollback verifies the target commit exists in the repository:

```python
repo.commit(original_git_sha)  # Raises ValueError if not found
```

### 5. No Force-Push

The system never performs force-push operations:

```python
# Uses safe git push (no --force)
origin.push(branch)
```

### 6. Token Protection

GitHub tokens are used for authentication but never logged:

```python
if github_token:
    auth_url = repository_url.replace("https://", f"https://{github_token}@")
    # Token not logged in commit messages or output
```

## Testing

### Run Unit Tests

```bash
cd backend
pytest tests/test_commit_service.py -v
```

### Test Coverage

Tests cover:
- ✅ Commit ID generation
- ✅ Failed validation rejection
- ✅ Invalid URL handling
- ✅ Empty commit history
- ✅ History clearing
- ✅ Audit log generation
- ✅ Git file changes application
- ✅ Git commit creation
- ✅ Repository cloning
- ✅ Git revert operations
- ✅ Full commit workflow
- ✅ Full rollback workflow
- ✅ Invalid commit ID handling
- ✅ Commit persistence
- ✅ Audit log generation

### Temporary Repositories

All tests use temporary local Git repositories created with `tempfile.mkdtemp()`. No tests push to GitHub or use the public `psf/requests` repository.

## Database Schema

### Commits Table

```sql
CREATE TABLE commits (
    id INTEGER PRIMARY KEY,
    commit_id VARCHAR(100) UNIQUE NOT NULL,
    git_sha VARCHAR(100) NOT NULL,
    repository_url VARCHAR(500) NOT NULL,
    change_request TEXT NOT NULL,
    target_files TEXT NOT NULL,  -- JSON array
    risk_level VARCHAR(20) NOT NULL,
    preview TEXT,
    validation_status VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL,  -- COMMITTED, PUSHED, ROLLED_BACK
    timestamp DATETIME NOT NULL,
    pushed_at DATETIME,
    branch VARCHAR(100)
);
```

### Rollbacks Table

```sql
CREATE TABLE rollbacks (
    id INTEGER PRIMARY KEY,
    rollback_commit_id VARCHAR(100) UNIQUE NOT NULL,
    git_sha VARCHAR(100) NOT NULL,
    original_commit_id VARCHAR(100) NOT NULL,
    repository_url VARCHAR(500) NOT NULL,
    timestamp DATETIME NOT NULL,
    status VARCHAR(20) NOT NULL,  -- ROLLED_BACK, PUSHED
    FOREIGN KEY (original_commit_id) REFERENCES commits(commit_id)
);
```

## Workflow Example

### 1. Analyze Repository

```bash
POST /analyze
{
  "repo_url": "https://github.com/owner/repo"
}
```

### 2. AI Analysis

```bash
POST /ai/modify
{
  "repository_url": "https://github.com/owner/repo",
  "change_request": "Add email validation"
}
```

Response includes file changes in JSON format:
```json
{
  "target_files": ["auth.py"],
  "preview": "{\"auth.py\": \"import re\\ndef validate_email(email):\\n    return re.match(r'[^@]+@[^@]+\\.[^@]+', email)\"}"
}
```

### 3. Validate Code

```bash
POST /test/validate
{
  "target_files": ["auth.py"],
  "risk_level": "Medium",
  "preview": "{\"auth.py\": \"...\"}"
}
```

### 4. Create Commit (Local)

```bash
POST /commit/create
{
  "repository_url": "https://github.com/owner/repo",
  "change_request": "Add email validation",
  "target_files": ["auth.py"],
  "risk_level": "Medium",
  "preview": "{\"auth.py\": \"...\"}",
  "validation_status": "READY",
  "push_to_github": false
}
```

This creates a real Git commit locally with SHA `a1b2c3d4...`.

### 5. Review and Push (Optional)

After reviewing the commit locally, push to GitHub:

```bash
POST /commit/create
{
  ...same as above...
  "push_to_github": true
}
```

### 6. Rollback (if needed)

```bash
POST /commit/rollback
{
  "commit_id": "commit_20250130123456_abc12345",
  "push_to_github": false
}
```

This performs `git revert` on the commit, creating a new commit SHA `f6e5d4c3...`.

## Troubleshooting

### Git Not Found

**Error**: `Failed to clone repository: git not found`

**Solution**: Install Git from https://git-scm.com/downloads

### Authentication Failed

**Error**: `Failed to push to GitHub: authentication failed`

**Solution**:
1. Check GITHUB_TOKEN in `.env`
2. Verify token has `repo` scope
3. For private repos, ensure token has write access

### Repository Not Found

**Error**: `Repository owner/repo not found`

**Solution**:
1. Verify repository URL is correct
2. Check repository is public or token has access
3. Ensure repository exists on GitHub

### Commit SHA Not Found

**Error**: `Commit SHA not found in repository`

**Solution**:
1. The commit may not exist in the cloned repository
2. Check if the repository URL matches the original commit
3. The commit may have been force-deleted

### Database Locked

**Error**: `database is locked`

**Solution**:
1. Stop the backend server
2. Delete `database/telebot.db`
3. Run `python -m app.db.init_db`
4. Restart the server

## Migration from Mock System

### Old System (Mock)
- In-memory storage (lost on restart)
- No Git operations
- No SHAs
- No real commits
- No GitHub integration

### New System (Real Git)
- SQLite persistence (survives restarts)
- Real Git operations
- Real Git SHAs
- Actual commits
- GitHub push support

### Data Migration

The old in-memory data cannot be migrated. The database starts empty. Old commits from the mock system are lost.

### Frontend Compatibility

The frontend is backward compatible:
- Old mock responses still work
- New Git SHA fields are optional in UI
- Default behavior is safe (no push)

## Security Considerations

### GitHub Token Storage
- Token stored in `.env` file (not in code)
- Never logged or exposed in API responses
- Used only for Git authentication

### Temporary Directories
- Each operation uses isolated temp directory
- Automatically cleaned up after operations
- No file leaks or leftover repositories

### Git Operations
- No force-push operations
- No destructive operations without confirmation
- All operations logged for audit trail

### Input Validation
- Repository URLs validated before operations
- File paths sanitized
- Commit IDs validated format

## Performance Considerations

### Cloning Overhead
- Each commit operation clones the repository
- Uses `--depth=1` (shallow clone) for speed
- Temporary directories cleaned up immediately

### Database Queries
- Indexed on `commit_id` and `repository_url`
- Efficient pagination for large histories
- Connection pooling via SQLAlchemy

### Network Operations
- Git clone/push are network-dependent
- Timeouts configured for Git operations
- Retry logic recommended for production

## Future Enhancements

Potential improvements:
1. **Branch Management**: Support for creating/switching branches
2. **Pull Requests**: Direct PR creation from commits
3. **Commit Signing**: GPG signing for verified commits
4. **Multi-Repo Support**: Operations across multiple repositories
5. **Async Operations**: Background Git operations with status tracking
6. **Diff Preview**: Show unified diff before commit
7. **Conflict Resolution**: Handle merge conflicts intelligently
8. **Commit Chaining**: Chain multiple commits before push

## License

This implementation is part of the TeleBot project. See main project LICENSE for details.
