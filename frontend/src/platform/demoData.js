// DEMO dataset for the TELEBOT dashboard. Illustrative only — clearly
// labelled DEMO in the UI. Never mixed with live API records.

const now = Date.now()
const ago = (min) => new Date(now - min * 60000).toISOString()

export const DEMO_REPOS = [
  { repository_url: 'https://github.com/acme/payments-api', repository_name: 'acme/payments-api', language: 'Python', private: true, events: 34 },
  { repository_url: 'https://github.com/acme/user-service', repository_name: 'acme/user-service', language: 'TypeScript', private: true, events: 27 },
  { repository_url: 'https://github.com/acme/web-frontend', repository_name: 'acme/web-frontend', language: 'JavaScript', private: false, events: 19 },
  { repository_url: 'https://github.com/acme/infra-scripts', repository_name: 'acme/infra-scripts', language: 'Shell', private: true, events: 12 },
]

let _id = 0
const ev = (op, category, type, status, desc, repo, branch, minAgo, extra = {}) => ({
  id: ++_id, event_id: `demo-ev-${_id}`, operation_id: op,
  session_id: 'demo-session', actor: extra.actor || null, category, event_type: type,
  status, description: desc, repository_url: repo?.repository_url || null,
  repository_name: repo?.repository_name || null, branch: branch || 'main',
  duration_ms: extra.duration ?? Math.floor(Math.random() * 4000) + 200,
  error: extra.error || null, related_id: extra.related || null,
  created_at: ago(minAgo),
})

function journey(repo, baseMin, label) {
  const op = `demo-op-${repo.repository_name.split('/')[1]}-${label}`
  const br = 'main'
  return [
    ev(op, 'github', 'oauth_completed', 'success', `GitHub account connected for ${repo.repository_name}`, repo, br, baseMin),
    ev(op, 'repository', 'analysis_requested', 'running', `Analysis requested for ${repo.repository_url}`, repo, br, baseMin - 1),
    ev(op, 'repository', 'analysis_completed', 'success', `Analysis completed for ${repo.repository_name} — ${repo.language}, moderate complexity`, repo, br, baseMin - 3),
    ev(op, 'repository', 'file_tree_retrieved', 'success', `File tree retrieved: 148 files across 12 directories`, repo, br, baseMin - 4),
    ev(op, 'security', 'risk_analysis_started', 'running', `Risk analysis for ${repo.repository_name}`, repo, br, baseMin - 6),
    ev(op, 'security', 'risk_analysis_completed', 'success', 'Risk Medium (score 42) — 3 findings', repo, br, baseMin - 8),
    ev(op, 'ai', 'ai_request_started', 'running', `AI modification requested for ${repo.repository_name}`, repo, br, baseMin - 12),
    ev(op, 'ai', 'ai_request_completed', 'success', 'AI analysis completed: 2 target files identified', repo, br, baseMin - 16),
    ev(op, 'ai', 'code_modification_completed', 'success', 'Code modification generated (Medium risk)', repo, br, baseMin - 20),
    ev(op, 'validation', 'validation_started', 'running', 'Validation for 2 files', repo, br, baseMin - 24),
    ev(op, 'validation', 'validation_completed', 'success', 'Validation PASSED — syntax + safety checks OK', repo, br, baseMin - 26),
    ev(op, 'version_control', 'commit_requested', 'running', `Commit requested for ${repo.repository_name}`, repo, br, baseMin - 30),
    ev(op, 'version_control', 'commit_created', 'success', `Commit ${op.slice(-6)} created (git ${Math.random().toString(16).slice(2, 10)})`, repo, br, baseMin - 33, { related: 'demo-commit' }),
  ]
}

const [R1, R2, R3, R4] = DEMO_REPOS
export const DEMO_EVENTS = [
  ...journey(R1, 45, 'j1'),
  ...journey(R2, 320, 'j2'),
  ...journey(R3, 1500, 'j3'),
  ...journey(R4, 4300, 'j4'),
  // a rollback journey
  ev('demo-op-r1-rollback', 'version_control', 'rollback_requested', 'running', `Rollback requested for commit on ${R1.repository_name}`, R1, 'main', 60),
  ev('demo-op-r1-rollback', 'version_control', 'rollback_completed', 'success', `Rollback completed — revert commit created (not pushed)`, R1, 'main', 64),
  // AI failure example
  ev('demo-op-ai-fail', 'ai', 'ai_request_started', 'running', `AI modification requested for ${R2.repository_name}`, R2, 'main', 90),
  ev('demo-op-ai-fail', 'ai', 'ai_request_failed', 'failure', 'AI modification failed: AI provider quota exceeded (RESOURCE_EXHAUSTED)', R2, 'main', 140, { error: '429 RESOURCE_EXHAUSTED' }),
  // security + telegram + system
  ev('demo-op-sec', 'security', 'risk_analysis_completed', 'success', 'Risk scan: 1 high, 2 medium findings on auth module', R1, 'main', 200),
  ev('demo-op-tg1', 'telegram', 'command_received', 'info', "Telegram command /analyze from @demo_user", null, null, 30, { actor: 'telegram:88012345' }),
  ev('demo-op-tg1', 'telegram', 'command_completed', 'success', "Telegram command '/analyze' finished", null, null, 32, { actor: 'telegram:88012345' }),
  ev('demo-op-tg2', 'telegram', 'command_received', 'info', "Telegram command /status from @demo_user", null, null, 500, { actor: 'telegram:88012345' }),
  ev('demo-op-tg2', 'telegram', 'command_failed', 'failure', "Telegram command '/status' failed: repo not found", null, null, 502, { actor: 'telegram:88012345', error: 'repo not found' }),
  ev('demo-op-github', 'github', 'oauth_completed', 'success', 'GitHub account @demo_dev connected', null, null, 700),
  ev('demo-op-github2', 'github', 'disconnected', 'success', 'GitHub account disconnected', null, null, 800),
  ev('demo-op-sys', 'system', 'api_get_health', 'success', 'GET /health -> 200', null, null, 15),
]

export const DEMO_COMMITS = [
  { commit_id: 'commit_demo_001', git_sha: 'a1b2c3d4e5', repository_url: R1.repository_url, branch: 'main', status: 'COMMITTED', pushed_at: null, timestamp: ago(33), change_request: 'Add retry logic to payment webhook handler', target_files: ['payments/webhook.py', 'payments/retry.py'] },
  { commit_id: 'commit_demo_002', git_sha: 'f6e7d8c9b0', repository_url: R2.repository_url, branch: 'main', status: 'COMMITTED', pushed_at: ago(400), timestamp: ago(410), change_request: 'Refactor session token validation', target_files: ['auth/session.py'] },
  { commit_id: 'commit_demo_003', git_sha: '1a2b3c4d5e', repository_url: R3.repository_url, branch: 'main', status: 'ROLLED_BACK', pushed_at: null, timestamp: ago(1600), change_request: 'Update dashboard chart dependencies', target_files: ['package.json'] },
  { commit_id: 'commit_demo_004', git_sha: '9f8e7d6c5b', repository_url: R1.repository_url, branch: 'main', status: 'COMMITTED', pushed_at: null, timestamp: ago(90), change_request: 'Fix null pointer in invoice serializer', target_files: ['payments/serializers.py'] },
]

export const DEMO_AI_MODS = [
  { repo: R1.repository_name, request: 'Add retry logic to payment webhook handler', files: ['payments/webhook.py'], status: 'completed', risk: 'Medium',
    diff: "--- a/payments/webhook.py\n+++ b/payments/webhook.py\n@@ -12,6 +12,15 @@\n def handle_webhook(payload):\n-    process(payload)\n+    for attempt in range(3):\n+        try:\n+            process(payload)\n+            break\n+        except TransientError:\n+            if attempt == 2: raise\n+            sleep(2 ** attempt)\n", summary: 'Wrapped webhook processing in exponential-backoff retry (3 attempts).' },
  { repo: R2.repository_name, request: 'Refactor session token validation', files: ['auth/session.py'], status: 'quota_error', risk: null,
    diff: null, summary: 'FAILED — AI provider daily quota exceeded (RESOURCE_EXHAUSTED). No code generated.' },
]

export const DEMO_VALIDATIONS = [
  { repo: R1.repository_name, files: 2, syntax: 'PASS', validation: 'PASS', overall: 'READY', time: ago(26) },
  { repo: R2.repository_name, files: 1, syntax: 'PASS', validation: 'FAIL', overall: 'REVIEW', time: ago(500), issues: ['Missing null-check in token parser'] },
  { repo: R3.repository_name, files: 3, syntax: 'FAIL', validation: 'FAIL', overall: 'BLOCKED', time: ago(1600), issues: ['SyntaxError: unexpected indent (line 44)'] },
]

export const DEMO_TELEGRAM = [
  { user: '@demo_user', command: '/analyze https://github.com/acme/payments-api', status: 'success', time: ago(32) },
  { user: '@demo_user', command: '/status', status: 'failure', time: ago(502), error: 'repo not found' },
  { user: '@demo_user', command: '/risk payments/webhook.py', status: 'success', time: ago(700) },
  { user: '@other_dev', command: '/commits', status: 'success', time: ago(1200) },
]

export const DEMO_RISK = {
  score: 42, level: 'Medium', findings: [
    { severity: 'high', file: 'auth/middleware.py', title: 'JWT secret fallback to default value', rec: 'Remove hardcoded fallback; fail closed.' },
    { severity: 'medium', file: 'payments/webhook.py', title: 'Webhook signature not verified on retry path', rec: 'Verify signature before each retry attempt.' },
    { severity: 'medium', file: 'utils/http.py', title: 'TLS verification disabled in dev helper', rec: 'Gate behind explicit env flag; never in prod.' },
    { severity: 'low', file: 'config/settings.py', title: 'Verbose error messages leak internals', rec: 'Sanitize exception responses.' },
  ],
}

export const DEMO_STATS = {
  total_events: 92, repositories: 4, by_status: { success: 71, failure: 6, running: 4, pending: 2, info: 9 },
  by_category: { repository: 24, ai: 12, security: 9, validation: 8, version_control: 10, github: 6, telegram: 8, system: 15 },
}
