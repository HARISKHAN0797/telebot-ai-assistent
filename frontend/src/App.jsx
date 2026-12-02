import { useState, useEffect } from 'react'
import Layout from './platform/Layout'
import { useDemo } from './platform/demo'
import { Overview, ActivityPage, AdminPage, ComingSoon, RepoJourney, CommitHistoryPage, RiskPage } from './platform/pages'
import { DemoOverview, DemoActivity, DemoJourney, DemoCommits, DemoRisk, DemoAI, DemoValidation, DemoTelegram, DemoAdmin } from './platform/demoPages'
import { NotificationsPage, FailuresPage, AnalyticsPage, IntelligencePage, WorkflowPage, RepoExplorerPage, CodeDiffPage, ReportsPage } from './platform/advanced'
import RepositoryAnalysis from './components/RepositoryAnalysis'
import AICodeModificationPage from './pages/AICodeModificationPage'
import TelegramBotPage from './pages/TelegramBotPage'
import CodeValidationPage from './pages/CodeValidationPage'
import SettingsPage from './pages/SettingsPage'

const PRESETS = {
  'analysis-history': { category: 'repository' },
  'ai-history': { category: 'ai' },
  'security-events': { category: 'security' },
  'test-history': { category: 'validation' },
  'rollbacks': { event_type: 'rollback' },
}

const TITLES = {
  overview: 'Overview', 'live-activity': 'Live Activity', activity: 'Activity History',
  repositories: 'Repository Analysis', 'repo-journey': 'Repository Journey',
  'ai-modifications': 'AI Code Modification', validation: 'Code Validation',
  telegram: 'Telegram Bot', risk: 'Risk Analysis', commits: 'Commit History',
  'admin-overview': 'Admin Overview', 'admin-users': 'User Management',
  'admin-audit': 'Admin Audit Logs',
  notifications: 'Notifications', settings: 'Settings', intelligence: 'Codebase Intelligence',
  failures: 'Failure Investigation', analytics: 'Analytics',
  'workflow-approvals': 'Approval Center', 'workflow-rollback-recs': 'Rollback Recommendations',
  'workflow-coverage': 'Test Coverage', 'workflow-health': 'Quality & Health',
  'workflow-compare': 'Modification Comparison', 'workflow-ai-review': 'AI Code Review',
}

const ADVANCED_ROUTES = {
  notifications: <NotificationsPage />, intelligence: <IntelligencePage />,
  failures: <FailuresPage />, analytics: <AnalyticsPage />,
  'workflow-approvals': <WorkflowPage section="approvals" />,
  'workflow-rollback-recs': <WorkflowPage section="rollback-recs" />,
  'workflow-coverage': <WorkflowPage section="coverage" />,
  'workflow-health': <WorkflowPage section="health" />,
  'workflow-compare': <WorkflowPage section="compare" />,
  'workflow-ai-review': <WorkflowPage section="ai-review" />,
  'repo-explorer': <RepoExplorerPage />, 'code-diff': <CodeDiffPage />, 'reports': <ReportsPage />,
}

const DEMO_PAGES = {
  overview: <DemoOverview />,
  'live-activity': <DemoActivity title="Live Activity" />,
  activity: <DemoActivity />,
  'analysis-history': <DemoActivity title="Analysis History" />,
  'ai-history': <DemoActivity title="AI Request History" />,
  'security-events': <DemoActivity title="Security Events" />,
  'test-history': <DemoActivity title="Test History" />,
  'file-activity': <DemoActivity title="File Activity" />,
  notifications: <DemoActivity title="Notifications" />,
  intelligence: <DemoJourney />,
  failures: <DemoActivity title="Failures" />,
  analytics: <DemoOverview />,
  'workflow-approvals': <DemoCommits />,
  'workflow-rollback-recs': <DemoCommits />,
  'workflow-coverage': <DemoValidation />,
  'workflow-health': <DemoRisk />,
  'workflow-compare': <DemoAI />,
  'workflow-ai-review': <DemoAI />,
  'repo-explorer': <DemoJourney />, 'code-diff': <DemoAI />, 'reports': <DemoOverview />,
  rollbacks: <DemoActivity title="Rollback History" />,
  'repo-journey': <DemoJourney />,
  repositories: <DemoJourney />,
  commits: <DemoCommits />,
  'ai-modifications': <DemoAI />,
  risk: <DemoRisk />,
  validation: <DemoValidation />,
  telegram: <DemoTelegram />,
}
const DEMO_ADMIN_PAGES = ['admin-overview', 'admin-users', 'admin-sessions', 'admin-audit']

function DarkWrap({ children }) {
  return <div className="rounded-xl bg-[#0f172a] p-4 md:p-6 min-h-full [&_*]:!text-slate-200">{children}</div>
}

function App() {
  const [page, setPage] = useState('overview')
  const { demo } = useDemo()

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const github = params.get('github')
    if (!github) return
    const result = { status: github }
    const reason = params.get('reason')
    if (reason) result.reason = reason
    sessionStorage.setItem('github_auth_result', JSON.stringify(result))
    params.delete('github'); params.delete('reason')
    const clean = params.toString()
    window.history.replaceState(null, '', window.location.pathname + (clean ? `?${clean}` : ''))
    if (github === 'connected') setPage('repositories')
  }, [])

  let content
  if (demo) {
    if (DEMO_ADMIN_PAGES.includes(page)) content = <DemoAdmin />
    else if (DEMO_PAGES[page]) content = DEMO_PAGES[page]
    else content = <ComingSoon title={TITLES[page] || 'Coming Soon'} />
  } else if (ADVANCED_ROUTES[page]) {
    content = ADVANCED_ROUTES[page]
  } else if (PRESETS[page]) {
    content = <ActivityPage preset={PRESETS[page]} />
  } else switch (page) {
    case 'overview': content = <Overview setPage={setPage} />; break
    case 'live-activity': content = <ActivityPage live />; break
    case 'activity': content = <ActivityPage />; break
    case 'repositories': content = <DarkWrap><RepositoryAnalysis /></DarkWrap>; break
    case 'repo-journey': content = <RepoJourney />; break
    case 'ai-modifications': content = <DarkWrap><AICodeModificationPage /></DarkWrap>; break
    case 'validation': content = <DarkWrap><CodeValidationPage /></DarkWrap>; break
    case 'telegram': content = <DarkWrap><TelegramBotPage /></DarkWrap>; break
    case 'settings': content = <DarkWrap><SettingsPage /></DarkWrap>; break
    case 'risk': content = <RiskPage />; break
    case 'commits': case 'rollbacks': content = <CommitHistoryPage />; break
    case 'admin-overview': case 'admin-users': case 'admin-sessions': case 'admin-audit':
      content = <AdminPage tab={page === 'admin-sessions' ? 'admin-users' : page} />; break
    case 'dashboard': content = <Overview setPage={setPage} />; break
    default: content = <ComingSoon title={TITLES[page] || 'Coming Soon'} />
  }

  return (
    <div className="dark">
      <Layout page={page} setPage={setPage} title={TITLES[page] || 'Page'}>
        {content}
      </Layout>
    </div>
  )
}

export default App
