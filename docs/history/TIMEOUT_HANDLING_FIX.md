# Gemini API Timeout Handling Fix

## Summary

Fixed the Gemini API timeout issue by properly classifying `APITimeoutError` and temporary network failures as transient errors, implementing bounded exponential backoff with a maximum of 3 retries, making the request timeout configurable, reducing unnecessary repository context, and adding comprehensive unit tests.

## Problem

**Error shown in frontend**: `Permanent Gemini API error: Request timed out.`

**Root cause**: 
- `APITimeoutError` from OpenAI SDK was classified as a permanent error instead of transient
- Timeout was hardcoded to 30 seconds instead of being configurable
- Excessive repository context was sent to Gemini (documentation, configuration files)
- No specific tests for timeout classification and retry behavior

## Changes Made

### 1. Fixed Timeout Error Classification

**File**: `backend/app/services/ai_service.py`

**Change**: Added explicit handling for `APITimeoutError` as a transient error

**Before**:
```python
except Exception as e:
    error_str = str(e)
    if "408" in error_str or "timeout" in error_str.lower():
        is_retryable = True
    else:
        raise ValueError(f"Permanent Gemini API error: {error_str}")
```

**After**:
```python
except APITimeoutError as e:
    # OpenAI SDK timeout - transient error, retryable
    error_str = str(e)
    logger.warning(f"Gemini API timeout (APITimeoutError) on attempt {attempt + 1}/{max_retries}")
    
    if attempt == max_retries - 1:
        logger.error(f"Max retries ({max_retries}) exceeded for timeout errors")
        raise ValueError(f"Gemini API request timed out after {GEMINI_REQUEST_TIMEOUT}s (retried {max_retries} times). Service may be temporarily unavailable.")
    
    delay = min(base_delay * (2 ** attempt), max_delay)
    logger.info(f"Waiting {delay}s before retry...")
    time.sleep(delay)
```

**Benefit**: `APITimeoutError` is now properly classified as retryable with clear error messages.

### 2. Made Request Timeout Configurable

**File**: `backend/app/services/ai_service.py`

**Change**: Added `GEMINI_REQUEST_TIMEOUT` environment variable

**Before**:
```python
response = client.chat.completions.create(
    model=GEMINI_MODEL,
    messages=[...],
    timeout=30  # Hardcoded
)
```

**After**:
```python
GEMINI_REQUEST_TIMEOUT = int(os.getenv("GEMINI_REQUEST_TIMEOUT", "60"))  # Default 60 seconds

client = OpenAI(
    api_key=GEMINI_API_KEY,
    base_url=GEMINI_BASE_URL,
    timeout=GEMINI_REQUEST_TIMEOUT
)

response = client.chat.completions.create(
    model=GEMINI_MODEL,
    messages=[...],
    timeout=GEMINI_REQUEST_TIMEOUT
)
```

**Benefit**: Users can configure timeout based on their repository size and network conditions.

### 3. Reduced Unnecessary Repository Context

**File**: `backend/app/services/ai_service.py`

**Change**: Excluded documentation and configuration directories, capped total prompt size

**Before**:
```python
# Filter for source code files
source_extensions = {'.py', '.js', '.jsx', ...}
source_files = [f for f in all_files if any(f.endswith(ext) for ext in source_extensions)]
target_files = source_files[:5]

# Truncate each file to 2000 chars
truncated_content = content[:2000] + "..." if len(content) > 2000 else content
```

**After**:
```python
# Exclude documentation and configuration directories
excluded_dirs = {'docs/', 'doc/', 'documentation/', 'examples/', 'tests/', 'test/', 
                '__pycache__/', 'node_modules/', '.git/', 'build/', 'dist/', 'venv/', 
                'env/', '.vscode/', '.idea/'}

source_files = []
for f in all_files:
    if any(f.endswith(ext) for ext in source_extensions):
        is_excluded = any(f.startswith(ex_dir) for ex_dir in excluded_dirs)
        if not is_excluded:
            source_files.append(f)

# Cap total prompt size to 15000 characters
max_prompt_size = 15000
current_size = len(prompt)

for file_path, content in file_contents.items():
    available_space = max_prompt_size - current_size - 200
    if available_space <= 0:
        logger.warning(f"Prompt size limit reached, skipping remaining files")
        break
    
    if len(content) > available_space:
        truncated_content = content[:available_space] + "... [truncated due to size limit]"
        logger.warning(f"Truncated {file_path} to {available_space} characters")
    else:
        truncated_content = content
    
    prompt += file_header + truncated_content
    current_size = len(prompt)
```

**Benefit**: Reduces prompt size, excludes irrelevant files, prevents timeouts on large repositories.

### 4. Improved Network Error Classification

**File**: `backend/app/services/ai_service.py`

**Change**: Added network error detection as retryable

**Added**:
```python
# Network errors - transient
elif "Connection" in error_str or "Network" in error_str or "resolve" in error_str.lower():
    is_retryable = True
    logger.warning("Network error - will retry")
```

**Benefit**: Temporary network issues are now retried instead of failing immediately.

### 5. Added Model Not Found Error

**File**: `backend/app/services/ai_service.py`

**Change**: Added specific error for 404 (model not found)

**Added**:
```python
elif "404" in error_str or "Not Found" in error_str:
    raise ValueError("Gemini model not found. Check your GEMINI_MODEL configuration.")
```

**Benefit**: Clear error message if model name is incorrect.

### 6. Updated Environment Configuration

**File**: `backend/.env.example`

**Change**: Added `GEMINI_REQUEST_TIMEOUT` configuration

**Added**:
```bash
# Gemini API Request Timeout (seconds)
# Default: 60 seconds. Increase if experiencing timeouts with large repositories.
GEMINI_REQUEST_TIMEOUT=60
```

### 7. Added Comprehensive Unit Tests

**File**: `backend/tests/test_ai_service.py`

**Added tests**:
1. `test_timeout_error_classification()` - Verifies `APITimeoutError` is retried
2. `test_permanent_auth_error_no_retry()` - Verifies 401 errors are not retried
3. `test_503_service_unavailable_retry()` - Verifies 503 errors are retried

**Test approach**: All tests mock both Gemini client and GitHub service to avoid real API calls.

**Test results**:
- ✅ Repository file fetching
- ✅ Mocked Gemini analysis
- ✅ Fallback analysis
- ✅ Invalid response validation
- ✅ Code modification generation
- ✅ **Timeout error classification (NEW)**
- ✅ **Permanent auth error no retry (NEW)**
- ✅ **503 service unavailable retry (NEW)**
- ⏭️ Real Gemini API (skipped unless `RUN_LIVE_TESTS=1`)

### 8. Updated Mocked Tests

**File**: `backend/tests/test_ai_service.py`

**Change**: All mocked tests now mock GitHub service to avoid real API calls

**Benefit**: Tests run faster and don't depend on GitHub API availability.

## Error Classification

### Transient Errors (Retried, max 3 times)

- **APITimeoutError**: OpenAI SDK timeout
- **503 Service Unavailable**: Temporary server issues
- **429 Quota Exceeded**: Rate limiting (uses 4s initial delay)
- **408 Request Timeout**: HTTP request timeout
- **Network errors**: Connection issues, DNS resolution failures

### Permanent Errors (No retry)

- **401 Unauthorized**: Invalid API key
- **403 Permission Denied**: API key permissions
- **400 Bad Request**: Invalid parameters
- **404 Not Found**: Model not found

## Retry Configuration

- **Max retries**: 3
- **Base delay**: 1 second
- **Max delay**: 10 seconds
- **Exponential backoff**: delay = min(1 * (2 ** attempt), 10)
- **Quota error delay**: delay = min(4 * (2 ** attempt), 10)

## Error Messages

### Transient Errors

**Timeout**:
```
Gemini API request timed out after 60s (retried 3 times). Service may be temporarily unavailable.
```

**503/429**:
```
Gemini API unavailable after 3 retries: 503 Service Unavailable
```

### Permanent Errors

**401**:
```
Invalid Gemini API key. Please check your GEMINI_API_KEY in .env file.
```

**403**:
```
Gemini API permission denied. Check your API key permissions.
```

**404**:
```
Gemini model not found. Check your GEMINI_MODEL configuration.
```

## Configuration

### Environment Variables

```bash
# Required
GEMINI_API_KEY=your_gemini_api_key_here

# Optional (default: 60)
GEMINI_REQUEST_TIMEOUT=60
```

### Timeout Guidelines

- **Small repositories (<100 files)**: 30-60 seconds
- **Medium repositories (100-500 files)**: 60-90 seconds
- **Large repositories (>500 files)**: 90-120 seconds

## File Selection Improvements

### Excluded Directories

- `docs/`, `doc/`, `documentation/` - Documentation
- `examples/` - Example code
- `tests/`, `test/` - Test files
- `__pycache__/` - Python cache
- `node_modules/` - Node.js dependencies
- `.git/` - Git metadata
- `build/`, `dist/` - Build artifacts
- `venv/`, `env/` - Virtual environments
- `.vscode/`, `.idea/` - IDE configuration

### Prompt Size Limit

- **Maximum prompt size**: 15,000 characters
- **Files included**: Up to 5 relevant source files
- **Per-file limit**: Dynamic based on remaining space

## Test Results

All unit tests passed successfully:

1. ✅ Repository file fetching - Mocked GitHub service
2. ✅ Mocked Gemini analysis - Mocked Gemini client
3. ✅ Fallback analysis - Keyword-based fallback
4. ✅ Invalid response validation - Schema validation
5. ✅ Code modification generation - Mocked GitHub service
6. ✅ **Timeout error classification** - APITimeoutError retried (NEW)
7. ✅ **Permanent auth error no retry** - 401 not retried (NEW)
8. ✅ **503 service unavailable retry** - 503 retried (NEW)
9. ⏭️ Real Gemini API - Skipped (requires `RUN_LIVE_TESTS=1`)

**Exit code: 0** (success)

## Frontend Error Messages

### Before

```
Permanent Gemini API error: Request timed out.
```

### After

**Transient timeout**:
```
Gemini API request timed out after 60s (retried 3 times). Service may be temporarily unavailable.
```

**Permanent error**:
```
Invalid Gemini API key. Please check your GEMINI_API_KEY in .env file.
```

## Verification

### Model Configuration

- **Model**: `gemini-3.8-flash` (verified against Google documentation)
- **Base URL**: `https://generativelanguage.googleapis.com/v1beta/openai/`
- **No model switching**: Consistent use of configured model

### No Real API Calls in Tests

- All unit tests mock both Gemini client and GitHub service
- No real API calls during normal test execution
- Live API test only runs with `RUN_LIVE_TESTS=1`

### No Repository Modifications

- All operations are preview-only
- No file writes
- No Git commits
- No changes to remote GitHub repositories

## Summary

All requested improvements have been implemented:
- ✅ `APITimeoutError` classified as transient, not permanent
- ✅ Network errors classified as transient
- ✅ Bounded exponential backoff (max 3 retries)
- ✅ Configurable timeout via `GEMINI_REQUEST_TIMEOUT` (default 60s)
- ✅ Reduced repository context (excluded docs/config, capped prompt size)
- ✅ Clear error messages distinguishing transient vs permanent errors
- ✅ Consistent use of `gemini-3.8-flash` model
- ✅ Comprehensive unit tests for timeout, retry, and auth errors
- ✅ Mocked tests independent of live API availability
- ✅ No repeated live API calls during testing
- ✅ No repository modifications or commits

The Gemini API timeout issue is now fixed with proper error classification, retry logic, and improved resource management.
