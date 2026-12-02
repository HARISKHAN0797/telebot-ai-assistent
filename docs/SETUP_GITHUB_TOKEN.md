# GitHub Token Setup Instructions

## Step 1: Create .env file

Create a new file named `.env` in the backend directory:

```
C:\Users\HARISKHAN\OneDrive\Desktop\TELEBOT(5th sem)\backend\.env
```

## Step 2: Add your GitHub token

Add the following line to the `.env` file:

```env
GITHUB_TOKEN=ghp_your_actual_github_token_here
```

Replace `ghp_your_actual_github_token_here` with your actual GitHub Personal Access Token.

## Step 3: Restart the backend server

Stop the current server (Ctrl+C) and restart:

```bash
cd backend
python -m uvicorn main:app --reload
```

## Step 4: Verify authentication

You should see this log message when the server starts:

```
INFO:app.services.github:GitHub token found - using authenticated requests
```

If you see this instead, the token was not loaded correctly:

```
INFO:app.services.github:No GitHub token found - using public requests (rate limited)
```

## Rate Limit Diagnostics

If you still encounter rate limits (403 errors), the logs will show:

```
ERROR:app.services.github:GitHub API rate limit exceeded
ERROR:app.services.github:Rate limit remaining: 0
ERROR:app.services.github:Rate limit resets at: 1234567890
```

## Getting a GitHub Token

1. Go to: https://github.com/settings/tokens
2. Click "Generate new token" → "Generate new token (classic)"
3. Select scope: `public_repo` (for public repositories)
4. Click "Generate token"
5. Copy the token (starts with `ghp_`)
6. Add it to your `.env` file

## Rate Limits

- **Without token**: 60 requests/hour
- **With token**: 5,000 requests/hour
