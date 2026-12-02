import { useState, useEffect, useCallback } from 'react'
import { api } from '../services/api'
import { useDemo } from './demo'
import { useTheme } from '../theme.jsx'
import { LayoutDashboard, Activity, History, Bell, FolderGit2, FolderTree, Route, Boxes, Image as ImageIcon, Sparkles, Wand2, FileDiff, GitCompare, CheckSquare, AlertTriangle, ShieldAlert, TrendingUp, BadgeCheck, Gauge, Wrench, HeartPulse, GitCommitHorizontal, Undo2, History as HistoryIcon, Flag, BarChart3, LineChart, UserRound, Settings, FileBarChart , Send, Bot, Search } from 'lucide-react'

const ICONS = {
  '◈': LayoutDashboard, '◉': Activity, '≡': History, '◍': Bell,
  '⌥': FolderGit2, '⊞': FolderTree, '⇉': Route, '⬡': Boxes, '◬': ImageIcon,
  '✦': Sparkles, '✎': Wand2, '⇄': FileDiff, '⇆': GitCompare, '✓': CheckSquare,
  '⚠': AlertTriangle, '⛨': ShieldAlert, '⬢': Bot, '☺': UserRound, '◔': Gauge,
  '★': BadgeCheck, '⚒': Wrench, '♥': HeartPulse, '⑂': GitCommitHorizontal,
  '↺': Undo2, '↩': HistoryIcon, '⚑': Flag, '▤': FileBarChart, '⚙': Settings,
  '✈': Send, '◫': BarChart3,
}

// Grouped navigation - every existing route/alias/flag preserved.
const NAV = [
  { section: 'Platform', items: [
    { id: 'overview', label: 'Overview', icon: '◈' },
    { id: 'live-activity', label: 'Live Activity', icon: '◉' },
    { id: 'activity', label: 'Activity History', icon: '≡' },
    { id: 'notifications', label: 'Notifications', icon: '◍' },
    { id: 'repositories', label: 'All Repositories', icon: '⌥' },
    { id: 'repo-explorer', label: 'Repository Explorer', icon: '⊞' },
    { id: 'repo-journey', label: 'Repository Journey', icon: '⇉' },
    { id: 'intelligence', label: 'Codebase Intelligence', icon: '⬡' },
    { id: 'architecture', label: 'Architecture Diagrams', icon: '◬', alias: 'intelligence' },
  ]},
  { section: 'AI Tools', items: [
    { id: 'ai-modifications', label: 'AI Modifications', icon: '✦' },
    { id: 'ai-review', label: 'AI Code Review', icon: '✎', alias: 'workflow-ai-review' },
    { id: 'impact', label: 'Change Impact', icon: '⇄', alias: 'intelligence' },
    { id: 'code-diff', label: 'Code Diff Viewer', icon: '⇄' },
    { id: 'compare', label: 'Modification Comparison', icon: '⇆', alias: 'workflow-compare' },
    { id: 'approvals', label: 'Approval Center', icon: '✓', alias: 'workflow-approvals' },
    { id: 'risk', label: 'Risk Analysis', icon: '⚠' },
    { id: 'security-findings', label: 'Security Findings', icon: '⛨', alias: 'risk' },
    { id: 'security-trends', label: 'Security Trends', icon: '◈', alias: 'analytics' },
  ]},
  { section: 'DevOps', items: [
    { id: 'validation', label: 'Validation Center', icon: '✓' },
    { id: 'coverage', label: 'Test Coverage', icon: '◔', alias: 'workflow-coverage' },
    { id: 'scorecard', label: 'Quality Scorecard', icon: '★', alias: 'workflow-health' },
    { id: 'techdebt', label: 'Technical Debt', icon: '⚒', alias: 'intelligence' },
    { id: 'health', label: 'Repository Health', icon: '♥', alias: 'workflow-health' },
    { id: 'commits', label: 'Commit History', icon: '⑂' },
    { id: 'rollbacks', label: 'Rollback History', icon: '↺' },
    { id: 'rollback-recs', label: 'Rollback Recommendations', icon: '↩', alias: 'workflow-rollback-recs' },
  ]},
  { section: 'System', items: [
    { id: 'failures', label: 'Failure Investigation', icon: '⚑' },
    { id: 'ai-usage', label: 'AI Usage & Cost', icon: '✦', alias: 'analytics' },
    { id: 'dev-analytics', label: 'Developer Analytics', icon: '◫', alias: 'analytics' },
    { id: 'github', label: 'GitHub', icon: '◍', alias: 'repositories' },
    { id: 'telegram', label: 'Telegram', icon: '✈' },
    { id: 'reports', label: 'Reports & Analytics', icon: '▤' },
    { id: 'settings', label: 'Settings', icon: '⚙' },
  ]},
]

const ADMIN_NAV = [
  { section: 'Administration', items: [
    { id: 'admin-overview', label: 'Admin Overview', icon: '⬢' },
    { id: 'admin-users', label: 'User Management', icon: '☺' },
    { id: 'admin-sessions', label: 'User Sessions', icon: '◔', alias: 'admin-users' },
  ]},
  { section: 'Monitoring', items: [
    { id: 'platform-activity', label: 'Platform Activity', icon: '◉', alias: 'activity' },
    { id: 'system-health', label: 'System Health', icon: '♥', soon: true },
    { id: 'api-monitoring', label: 'API Monitoring', icon: '⇄', alias: 'activity' },
    { id: 'ai-monitoring', label: 'AI Provider Monitoring', icon: '✦', alias: 'activity' },
    { id: 'integration-monitoring', label: 'Integration Monitoring', icon: '◍', alias: 'activity' },
  ]},
  { section: 'Security', items: [
    { id: 'admin-security', label: 'Security Events', icon: '⛨', alias: 'activity' },
    { id: 'admin-audit', label: 'Admin Audit Logs', icon: '≡' },
  ]},
  { section: 'Configuration', items: [
    { id: 'platform-settings', label: 'Platform Settings', icon: '⚙', soon: true },
    { id: 'access-control', label: 'Access Control', icon: '⚿', soon: true },
  ]},
]

function StatusDot({ status }) {
  const color = { success: '#22c55e', failure: '#ef4444', running: '#3b82f6', pending: '#eab308', info: '#64748b' }[status] || '#64748b'
  return <span className="inline-block w-2 h-2 rounded-full mr-2" style={{ background: color }} />
}

function NavGroup({ sec, page, go, collapsedGroups, toggleGroup }) {
  const open = !collapsedGroups.includes(sec.section)
  return (
    <div>
      <button onClick={() => toggleGroup(sec.section)}
        className="w-full flex items-center justify-between px-2 mb-1.5 pt-1 text-[10px] font-semibold uppercase tracking-widest text-slate-500 hover:text-slate-300">
        <span>{sec.section}</span>
        <span className={`transition-transform ${open ? '' : '-rotate-90'}`}>▾</span>
      </button>
      {open && sec.items.map(item => {
        const active = page === (item.alias || item.id) || (!item.alias && page === item.id)
        return (
          <button key={item.id} disabled={item.soon} onClick={() => go(item.id, item)} title={item.label}
            className={`w-full flex items-center gap-2 px-2 py-1.5 rounded-md text-[13px] text-left transition-colors mb-0.5
              ${active ? 'bg-blue-600/20 text-blue-300 border border-blue-500/30' : item.soon ? 'text-slate-600 cursor-not-allowed' : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200 border border-transparent'}`}>
            {(() => { const I = ICONS[item.icon] || LayoutDashboard; return <I size={15} className="shrink-0 opacity-80" /> })()}
            <span className="truncate">{item.label}{item.soon ? ' · soon' : ''}</span>
          </button>
        )
      })}
    </div>
  )
}

export default function Layout({ page, setPage, title, children }) {
  const { demo, setDemo } = useDemo()
  const { theme, toggle: toggleTheme } = useTheme()
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [closedGroups, setClosedGroups] = useState(() => JSON.parse(localStorage.getItem('telebot_nav_groups') || '[]'))
  const [ghStatus, setGhStatus] = useState(null)
  const [isAdmin, setIsAdmin] = useState(false)
  const [search, setSearch] = useState('')

  useEffect(() => {
    api.getGitHubAuthStatus().then(s => setGhStatus(s)).catch(() => setGhStatus(null))
    api.getAdminMe().then(m => setIsAdmin(!!m.is_admin)).catch(() => {})
  }, [])

  const toggleGroup = useCallback((name) => {
    setClosedGroups(prev => {
      const next = prev.includes(name) ? prev.filter(x => x !== name) : [...prev, name]
      localStorage.setItem('telebot_nav_groups', JSON.stringify(next))
      return next
    })
  }, [])

  const nav = isAdmin ? [...NAV, ...ADMIN_NAV] : NAV
  const section = nav.find(sec => sec.items.some(i => page === (i.alias || i.id)))?.section || ''
  const go = useCallback((id, item) => {
    if (item.soon) return
    setPage(item.alias || id)
    setMobileOpen(false)
  }, [setPage])

  const sidebar = (
    <div className="flex flex-col h-full">
      <div className="flex items-center gap-2 px-4 h-14 border-b border-slate-800/60 shrink-0">
        <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-blue-500 via-violet-500 to-cyan-400 flex items-center justify-center text-white font-bold text-sm shrink-0">T</div>
        <span className="font-semibold text-white truncate tracking-tight">TELEBOT</span>
        <button onClick={() => { setCollapsed(!collapsed); setMobileOpen(false) }} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} title={collapsed ? "Expand" : "Collapse"} className="ml-auto text-slate-400 hover:text-white text-xs px-1">{collapsed ? '»' : '«'}</button>
      </div>
      <nav className="flex-1 overflow-y-auto py-3 px-2 space-y-5">
        {nav.map(sec => <NavGroup key={sec.section} sec={sec} page={page} go={go} collapsedGroups={closedGroups} toggleGroup={toggleGroup} />)}
      </nav>
      <div className="p-3 border-t border-slate-800/60 text-xs text-slate-500 shrink-0">
        <div className="flex items-center gap-2 mb-1">
          <StatusDot status={ghStatus && ghStatus.connected ? 'success' : 'info'} />
          <span className="truncate">{ghStatus && ghStatus.connected ? `GitHub: @${ghStatus.github_login || 'connected'}` : 'GitHub: not connected'}</span>
        </div>
        {isAdmin && <div className="text-violet-400">Admin mode</div>}
      </div>
    </div>
  )

  return (
    <div className="flex h-screen bg-[#0b0f17] text-slate-200 overflow-hidden">
      {/* Desktop sidebar */}
      <aside className={`hidden lg:flex flex-col border-r border-slate-800/60 bg-[#0d1526] transition-all ${collapsed ? 'w-14' : 'w-60'}`}>
        {sidebar}
      </aside>
      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
          <aside className="absolute left-0 top-0 bottom-0 w-64 bg-[#0d1526] border-r border-slate-800/60">{sidebar}</aside>
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0">
        {demo && (
          <div className="bg-amber-500/15 border-b border-amber-500/30 text-amber-300 text-center text-xs font-semibold py-1.5 px-4 tracking-wide">
            ⚠ DEMO MODE — illustrative sample data is being shown. Toggle to LIVE in the top bar.
          </div>
        )}
        <header className="h-14 flex items-center gap-3 px-4 border-b border-slate-800/60 bg-[#0d1526]/80">
          <button onClick={() => setMobileOpen(true)} className="lg:hidden text-slate-300 hover:text-white text-lg px-1" aria-label="Open navigation menu">☰</button>
          <nav className="hidden sm:flex items-center gap-1.5 text-xs text-slate-500 truncate mr-2" aria-label="Breadcrumb">
            <span className="text-slate-400 font-medium">TELEBOT</span>
            {section && <><span className="text-slate-600">/</span><span>{section}</span></>}
            <span className="text-slate-600">/</span>
            <span className="text-slate-300 font-medium">{title}</span>
          </nav>
          <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search activity, repos, events…"
            className="flex-1 max-w-md min-w-0 bg-slate-900/60 border border-slate-700/60 rounded-md px-3 py-1.5 text-sm outline-none focus:border-blue-500" />
          <input type="password" placeholder="API key (protected ops)"
            defaultValue={sessionStorage.getItem('telebot_api_key') || ''}
            onChange={e => {
              if (e.target.value) sessionStorage.setItem('telebot_api_key', e.target.value)
              else sessionStorage.removeItem('telebot_api_key')
            }}
            className="hidden xl:block w-44 bg-slate-900/60 border border-slate-700/60 rounded-md px-2 py-1.5 text-xs outline-none focus:border-blue-500"
            title="Backend API key for protected operations. sessionStorage only; never bundled." />
          <div className="ml-auto flex items-center gap-2 text-xs text-slate-400">
            <button onClick={toggleTheme} aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`} title={`Theme: ${theme}`}
              className="px-2.5 py-1.5 rounded-md border border-slate-700/60 bg-slate-800/60 hover:text-white text-sm">
              {theme === 'dark' ? '☾' : '☀'}
            </button>
            <span className="hidden md:inline">Session {sessionStorage.getItem('telebot_api_key') ? '· API key set' : '· public'}</span>
            <button onClick={() => setDemo(!demo)}
              className={`px-3 py-1.5 rounded-md text-xs font-semibold border ${demo ? 'bg-amber-500/20 border-amber-500/50 text-amber-300' : 'bg-slate-800/60 border-slate-700 text-slate-400 hover:text-white'}`}>
              {demo ? 'DEMO' : 'LIVE'}
            </button>
            <div className="w-7 h-7 rounded-full bg-gradient-to-br from-violet-500 to-blue-500 flex items-center justify-center text-white text-xs">U</div>
          </div>
        </header>
        <main className="flex-1 overflow-y-auto p-4 md:p-6">{children}</main>
      </div>
    </div>
  )
}
