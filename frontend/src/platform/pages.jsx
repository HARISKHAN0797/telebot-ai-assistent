import { useState, useEffect, useCallback } from 'react'
import { api } from '../services/api'
import { Card, Badge, Button, EmptyState, ConfirmDialog, Skeleton, Input, Textarea, Select } from '../components/ui.jsx'
import { LayoutDashboard, FolderGit2, Sparkles, ShieldAlert, GitCommitHorizontal, Clock, CheckCircle2, XCircle, Loader, CircleDot, FolderSearch, Activity, FileCode2, FileBarChart, FlaskConical, Send, Bell } from 'lucide-react'

export const card = 'rounded-xl border border-slate-800/70 bg-[#10151f] p-4 shadow-sm'
export const th = 'text-left text-[11px] uppercase tracking-wide text-slate-500 px-3 py-2'
export const td = 'px-3 py-2 text-[13px] border-t border-slate-800/50'

export function StatusBadge({ s }) {
  const c = { success: 'bg-emerald-500/15 text-emerald-400', failure: 'bg-red-500/15 text-red-400',
    running: 'bg-blue-500/15 text-blue-400', pending: 'bg-yellow-500/15 text-yellow-400', info: 'bg-slate-500/15 text-slate-400' }[s] || 'bg-slate-500/15 text-slate-400'
  return <span className={`px-2 py-0.5 rounded-full text-[11px] ${c}`}>{s}</span>
}

const KPI = [
  { label: 'Total events', icon: Activity, tone: 'text-blue-400 bg-blue-500/10' },
  { label: 'Repositories', icon: FolderGit2, tone: 'text-violet-400 bg-violet-500/10' },
  { label: 'Succeeded', icon: CheckCircle2, tone: 'text-emerald-400 bg-emerald-500/10' },
  { label: 'Failed', icon: XCircle, tone: 'text-red-400 bg-red-500/10' },
  { label: 'Running', icon: Loader, tone: 'text-cyan-400 bg-cyan-500/10' },
  { label: 'Pending', icon: Clock, tone: 'text-amber-400 bg-amber-500/10' },
]
const CAT_ICON = { repository: FolderSearch, ai: Sparkles, validation: FlaskConical, security: ShieldAlert, git: GitCommitHorizontal, telegram: Send, system: Bell }
const STATUS_ICON = { success: CheckCircle2, failure: XCircle, running: Loader, pending: Clock }
const WF_STAGES = ['analysis', 'ai', 'modify', 'risk', 'validation', 'approval', 'commit', 'rollback']
const WF_LABEL = { analysis: 'Repository Understanding', ai: 'Investigation', modify: 'Code Modification', risk: 'Risk Analysis', validation: 'Validation', approval: 'Human Review', commit: 'Commit', rollback: 'Rollback' }
const QUICK = [
  ['repositories', 'Repository Analysis', FolderSearch], ['ai-modifications', 'AI Modification', Sparkles],
  ['risk', 'Risk Assessment', ShieldAlert], ['validation', 'Validation', FlaskConical],
  ['commits', 'Commit History', GitCommitHorizontal], ['telegram', 'Telegram', Send], ['reports', 'Reports', FileBarChart],
]

function groupActivity(events) {
  const out = []
  ;(events || []).forEach(e => {
    const isPoll = /auth\/status|status.*check|poll|heartbeat/i.test(e.event_type || '') || /auth|telegram.*status/i.test(e.category || '')
    const last = out[out.length - 1]
    if (isPoll && last && last._authGroup) { last._authCount++; return }
    if (isPoll) { out.push({ ...e, _authGroup: true, _authCount: 1 }); return }
    out.push(e)
  })
  return out
}

function StatusChip({ ok, label, detail }) {
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs border ${ok ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300' : 'border-slate-700 bg-slate-800/60 text-slate-400'}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${ok ? 'bg-emerald-400' : 'bg-slate-500'}`} />
      {label}{detail ? ` · ${detail}` : ''}
    </span>
  )
}

export function Overview({ setPage }) {
  const [stats, setStats] = useState(null)
  const [repos, setRepos] = useState([])
  const [gh, setGh] = useState(null)
  const [tg, setTg] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => {
    api.getStatsOverview().then(setStats).catch(e => setErr(e.message))
    api.getRepos().then(d => {
      const seen = new Map()
      ;(d.repos || []).forEach(r => {
        const m = (r.repository_url || '').match(/github\.com\/([^/]+)\/([^/?#]+)/)
        const key = m ? `${m[1]}/${m[2]}`.toLowerCase() : (r.repository_name || r.repository_url || '').toLowerCase()
        const prev = seen.get(key)
        if (!prev || (r.repository_name && !prev.repository_name)) seen.set(key, { ...r, repository_name: r.repository_name || key.split('/').pop() })
        else if (!prev.repository_url && r.repository_url) prev.repository_url = r.repository_url
      })
      setRepos([...seen.values()])
    }).catch(() => {})
    api.getGitHubAuthStatus().then(setGh).catch(() => setGh(null))
    api.getTelegramStatus().then(setTg).catch(() => setTg(null))
  }, [])
  if (err) return <Card className="p-6"><p className="text-red-400">{err}</p></Card>
  if (!stats) return <Card className="p-6"><Skeleton lines={6} /></Card>

  const cards = [
    ['Total events', stats.total_events], ['Repositories', stats.repositories],
    ['Success', stats.by_status?.success || 0], ['Failures', stats.by_status?.failure || 0],
    ['Running', stats.by_status?.running || 0], ['Pending', stats.by_status?.pending || 0],
  ]
  const total = stats.total_events || 0
  const successPct = total ? Math.round(((stats.by_status?.success || 0) / total) * 100) : 0
  const activity = groupActivity(stats.recent_events).slice(0, 10)
  const recent = stats.recent_events || []

  // workflow monitor: stage completion derived from real event categories/types
  const stageHits = {}
  recent.forEach(e => {
    const hay = `${e.event_type || ''} ${e.category || ''}`.toLowerCase()
    WF_STAGES.forEach(st => { if (hay.includes(st) || (st === 'ai' && /ai|modify/.test(hay)) || (st === 'commit' && /commit/.test(hay)) || (st === 'rollback' && /rollback/.test(hay))) stageHits[st] = (stageHits[st] || 0) + 1 })
  })
  const failures = (stats.by_status?.failure || 0)
  const pendingApprovals = (stats.by_status?.pending || 0)

  return (
    <div className="space-y-6 max-w-6xl">
      {/* Platform header */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-2">
          <LayoutDashboard size={22} className="text-violet-400" />
          <div>
            <h1 className="text-2xl font-bold text-white tracking-tight">Command Center</h1>
            <p className="text-sm text-slate-400">AI engineering operations — live platform data</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 ml-auto">
          <StatusChip ok={!!gh?.connected} label="GitHub" detail={gh?.connected ? `@${gh.github_login || 'linked'}` : (repos.length ? 'repos cached · not linked' : 'not connected')} />
          <StatusChip ok={tg?.bot_status === 'active'} label="Telegram" detail={tg?.bot_status === 'active' ? `${tg.connected_users || 0} sessions` : (tg ? 'configured · inactive' : 'unknown')} />
          <StatusChip ok={true} label="AI" detail="OpenRouter" />
          <Badge tone="blue">{total} events</Badge>
        </div>
      </div>

      {/* Engineering metrics */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
        {cards.map(([l, v], i) => {
          const Icon = KPI[i].icon
          return (
            <Card key={l} className="p-4 transition-all hover:border-slate-600 hover:-translate-y-0.5">
              <div className={`w-9 h-9 rounded-lg flex items-center justify-center mb-3 ${KPI[i].tone}`}><Icon size={17} /></div>
              <div className="text-[11px] uppercase tracking-wider text-slate-500 font-medium">{l}</div>
              <div className="text-2xl font-bold text-white mt-1 tabular-nums">{v ?? 0}</div>
            </Card>
          )
        })}
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        {/* Workflow monitor */}
        <Card className="p-5 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-white">Engineering workflow</h3>
            <span className="text-xs text-slate-500">recent event counts per stage — not live task status</span>
          </div>
          <div className="flex items-center gap-1 overflow-x-auto pb-1 -mx-1 px-1">
            {WF_STAGES.map((st, i) => {
              const n = stageHits[st] || 0
              const active = n > 0
              return (
                <div key={st} className="flex items-center gap-1">
                  {i > 0 && <span className="text-slate-700 text-[10px]">→</span>}
                  <div title={`${WF_LABEL[st]} — ${n} recent event(s)`}
                    className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-xs transition-colors ${active ? 'border-blue-500/30 bg-blue-500/10 text-blue-200' : 'border-slate-800 bg-slate-900/40 text-slate-500'}`}>
                    <CircleDot size={11} className={active ? 'text-blue-400' : 'text-slate-600'} />
                    <span className="hidden sm:inline">{WF_LABEL[st]}</span>
                    <span className="sm:hidden">{st.slice(0, 4)}</span>
                    {active && <span className="text-[10px] text-slate-400 tabular-nums">×{n}</span>}
                  </div>
                </div>
              )
            })}
          </div>
          <div className="grid grid-cols-3 gap-3 mt-4">
            <div className="rounded-lg bg-slate-800/40 p-3"><div className="text-lg font-bold text-emerald-400 tabular-nums">{successPct}%</div><div className="text-[11px] text-slate-500">success rate</div></div>
            <div className="rounded-lg bg-slate-800/40 p-3"><div className="text-lg font-bold text-red-400 tabular-nums">{failures}</div><div className="text-[11px] text-slate-500">failures (30d window)</div></div>
            <div className="rounded-lg bg-slate-800/40 p-3"><div className="text-lg font-bold text-amber-400 tabular-nums">{pendingApprovals}</div><div className="text-[11px] text-slate-500">pending events</div></div>
          </div>
        </Card>

        {/* Repository intelligence */}
        <Card className="p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-white">Repositories</h3>
            {setPage && <button onClick={() => setPage('repositories')} className="text-xs text-blue-400 hover:text-blue-300">Open →</button>}
          </div>
          {repos.length ? (
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {repos.slice(0, 8).map(r => (
                <button key={r.repository_url} onClick={() => setPage && setPage('repositories')}
                  className="w-full flex items-center gap-2.5 rounded-lg border border-slate-800/70 px-3 py-2 text-left hover:border-slate-600 transition-colors">
                  <FolderGit2 size={14} className="text-violet-400 shrink-0" />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span className="text-[13px] text-slate-200 truncate">{r.repository_name}</span>
                      {r.private !== undefined && <span className={`text-[9px] px-1 rounded ${r.private ? 'bg-violet-500/15 text-violet-300' : 'bg-slate-700/50 text-slate-400'}`}>{r.private ? 'private' : 'public'}</span>}
                    </div>
                    <div className="text-[11px] text-slate-500 truncate">{r.owner || r.repository_url?.replace('https://github.com/', '').split('/')[0]}/{r.repository_name}{r.default_branch ? ` · ${r.default_branch}` : ''}</div>
                  </div>
                  <span className="text-[10px] text-slate-500 tabular-nums">{r.event_count} events</span>
                </button>
              ))}
            </div>
          ) : (
            <EmptyState icon="⌥" title="No repositories yet" hint="Analyze a repository to start building intelligence." />
          )}
        </Card>
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        {/* Activity timeline */}
        <Card className="p-5 lg:col-span-2">
          <h3 className="text-sm font-semibold text-white mb-4">Engineering activity</h3>
          {activity.length ? (
            <div className="relative">
              <div className="absolute left-[15px] top-2 bottom-2 w-px bg-slate-800" />
              <div className="space-y-1">
                {activity.map(e => {
                  const Icon = STATUS_ICON[e.status] || CircleDot
                  const tone = e.status === 'success' ? 'text-emerald-400' : e.status === 'failure' ? 'text-red-400' : e.status === 'running' ? 'text-cyan-400' : 'text-amber-400'
                  return (
                    <div key={e.id} className="relative flex items-center gap-3 py-2 pl-10 hover:bg-slate-800/30 rounded-lg px-2 -mx-2 transition-colors">
                      <span className="absolute left-0 w-8 h-8 rounded-full bg-[#10151f] border border-slate-800 flex items-center justify-center">
                        <Icon size={14} className={tone} />
                      </span>
                      <StatusBadge s={e.status} />
                      <span className="text-[13px] text-slate-300 flex-1 truncate">
                        {e._authCount > 1 ? `System health check ×${e._authCount}` : e.description}
                      </span>
                      <span className="text-[11px] text-slate-500 tabular-nums shrink-0">{e.created_at?.slice(5, 16).replace('T', ' ')}</span>
                    </div>
                  )
                })}
              </div>
            </div>
          ) : (
            <EmptyState icon="≡" title="No activity recorded" hint="Events will appear here as you use TELEBOT." />
          )}
        </Card>

        {/* Category breakdown */}
        <Card className="p-5">
          <h3 className="text-sm font-semibold text-white mb-4">Events by category</h3>
          <div className="space-y-3">
            {Object.entries(stats.by_category || {}).map(([k, v]) => {
              const Icon = CAT_ICON[k] || CircleDot
              const pct = total ? Math.round((v / total) * 100) : 0
              return (
                <div key={k} className="flex items-center gap-3">
                  <div className="w-8 h-8 rounded-lg bg-slate-800/70 flex items-center justify-center shrink-0"><Icon size={15} className="text-slate-400" /></div>
                  <div className="flex-1 min-w-0">
                    <div className="flex justify-between text-[13px] mb-1">
                      <span className="text-slate-300 capitalize truncate">{k.replace('_', ' ')}</span>
                      <span className="text-slate-400 tabular-nums">{v} · {pct}%</span>
                    </div>
                    <div className="h-1.5 bg-slate-800 rounded-full overflow-hidden">
                      <div className="h-full rounded-full bg-gradient-to-r from-blue-500 to-violet-500 transition-all" style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                </div>
              )
            })}
            {!Object.keys(stats.by_category || {}).length && <EmptyState icon="◇" title="No events yet" hint="Analyze a repository to begin recording activity." />}
          </div>
          <p className="text-[11px] text-slate-600 mt-4">Validation shown is static AST syntax checking — not test execution.</p>
        </Card>
      </div>

      {/* Quick access */}
      <Card className="p-5">
        <h3 className="text-sm font-semibold text-white mb-3">Quick access</h3>
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2">
          {QUICK.map(([id, label, Icon]) => (
            <button key={id} onClick={() => setPage && setPage(id)}
              className="flex flex-col items-center gap-1.5 rounded-xl border border-slate-800/70 px-3 py-3 text-slate-400 hover:text-slate-100 hover:border-slate-600 hover:bg-slate-800/40 transition-all">
              <Icon size={17} className="text-blue-400" />
              <span className="text-[11px] font-medium">{label}</span>
            </button>
          ))}
        </div>
      </Card>
    </div>
  )
}

export function ActivityPage({ live, preset }) {
  const [data, setData] = useState({ events: [], total: 0 })
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState({ category: preset?.category || '', status: preset?.status || '', q: '', event_type: preset?.event_type || '', repository_url: preset?.repository_url || '' })
  const [detail, setDetail] = useState(null)
  const [err, setErr] = useState(null)

  const load = useCallback(() => {
    api.getActivity({ category: filters.category, status: filters.status, q: filters.q,
      event_type: filters.event_type, repository_url: filters.repository_url, page, page_size: live ? 25 : 50 })
      .then(d => { setData(d); setErr(null) })
      .catch(e => setErr(e.message))
  }, [filters, page, live])

  useEffect(() => { load() }, [load])
  useEffect(() => {
    if (!live) return
    const t = setInterval(load, 5000)
    return () => clearInterval(t)
  }, [live, load])

  const pages = Math.max(1, Math.ceil((data.total || 0) / (live ? 25 : 50)))

  return (
    <div className="space-y-4">
      {!live && (
        <div className="flex flex-wrap gap-2">
          <select value={filters.category} onChange={e => { setFilters({ ...filters, category: e.target.value }); setPage(1) }}
            className="bg-[#111a2e] border border-slate-700 rounded-md px-2 py-1.5 text-sm">
            <option value="">All categories</option>
            {['github', 'repository', 'ai', 'security', 'validation', 'version_control', 'telegram', 'system'].map(c => <option key={c} value={c}>{c}</option>)}
          </select>
          <select value={filters.status} onChange={e => { setFilters({ ...filters, status: e.target.value }); setPage(1) }}
            className="bg-[#111a2e] border border-slate-700 rounded-md px-2 py-1.5 text-sm">
            <option value="">All statuses</option>
            {['success', 'failure', 'running', 'pending', 'info'].map(s => <option key={s} value={s}>{s}</option>)}
          </select>
          <input value={filters.q} onChange={e => { setFilters({ ...filters, q: e.target.value }); setPage(1) }} placeholder="Search…"
            className="bg-[#111a2e] border border-slate-700 rounded-md px-2 py-1.5 text-sm flex-1 min-w-40" />
          <a href={`${window.location.origin.replace('5173', '8000')}/api/activity/export`} className="text-blue-400 text-sm self-center">Export CSV</a>
        </div>
      )}
      {live && <p className="text-xs text-slate-500">Auto-refreshes every 5s · {data.total} events</p>}
      {err && <div className={card}><p className="text-red-400">{err}</p></div>}
      <div className={`${card} overflow-x-auto`}>
        <table className="w-full">
          <thead><tr>
            <th className={th}>Status</th><th className={th}>Category</th><th className={th}>Event</th>
            <th className={th}>Repository</th><th className={th}>Description</th><th className={th}>Time</th>
          </tr></thead>
          <tbody>
            {(data.events || []).map(e => (
              <tr key={e.id} onClick={() => api.getActivityDetail(e.event_id).then(d => setDetail(d.event)).catch(() => {})}
                className="hover:bg-slate-800/40 cursor-pointer">
                <td className={td}><StatusBadge s={e.status} /></td>
                <td className={`${td} capitalize text-slate-400`}>{(e.category || '').replace('_', ' ')}</td>
                <td className={`${td} font-mono text-[12px] text-blue-300`}>{e.event_type}</td>
                <td className={`${td} text-slate-300 max-w-40 truncate`}>{e.repository_name || '—'}</td>
                <td className={`${td} text-slate-300 max-w-md truncate`}>{e.description}</td>
                <td className={`${td} text-slate-500 whitespace-nowrap`}>{e.created_at?.slice(5, 19).replace('T', ' ')}</td>
              </tr>
            ))}
            {!(data.events || []).length && !err && (
              <tr><td colSpan={6} className={`${td} text-center text-slate-500 py-8`}>No activity recorded yet. Run an analysis to generate events.</td></tr>
            )}
          </tbody>
        </table>
      </div>
      {!live && pages > 1 && (
        <div className="flex gap-2 items-center text-sm">
          <button disabled={page <= 1} onClick={() => setPage(p => p - 1)} className="px-3 py-1 bg-slate-800 rounded disabled:opacity-40">← Prev</button>
          <span className="text-slate-400">Page {page} / {pages} · {data.total} events</span>
          <button disabled={page >= pages} onClick={() => setPage(p => p + 1)} className="px-3 py-1 bg-slate-800 rounded disabled:opacity-40">Next →</button>
        </div>
      )}
      {detail && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50" onClick={() => setDetail(null)}>
          <div className={`${card} max-w-2xl w-full max-h-[80vh] overflow-y-auto`} onClick={e => e.stopPropagation()}>
            <div className="flex justify-between items-start mb-3">
              <h3 className="font-semibold text-white">{detail.event_type}</h3>
              <button onClick={() => setDetail(null)} className="text-slate-400 hover:text-white">✕</button>
            </div>
            <div className="grid grid-cols-2 gap-2 text-[13px] mb-3">
              {[['Status', <StatusBadge key="s" s={detail.status} />], ['Category', detail.category], ['Operation', detail.operation_id],
                ['Repository', detail.repository_name || detail.repository_url], ['Branch', detail.branch],
                ['Duration', detail.duration_ms != null ? `${detail.duration_ms}ms` : '—'], ['Actor', detail.actor || '—'],
                ['Time', detail.created_at]].map(([k, v]) => (
                <div key={k} className="bg-slate-900/50 rounded p-2"><div className="text-[11px] text-slate-500">{k}</div><div className="text-slate-200">{v}</div></div>
              ))}
            </div>
            <p className="text-[13px] text-slate-300 mb-2">{detail.description}</p>
            {detail.error && <p className="text-[13px] text-red-400 mb-2">Error: {detail.error}</p>}
            {(detail.operation_events || []).length > 1 && (
              <div>
                <h4 className="text-xs uppercase text-slate-500 mb-1">Operation journey ({detail.operation_events.length} events)</h4>
                {detail.operation_events.map(e => (
                  <div key={e.id} className="flex items-center gap-2 py-1 text-[12px]">
                    <StatusBadge s={e.status} /><span className="text-blue-300 font-mono">{e.event_type}</span>
                    <span className="text-slate-400 truncate flex-1">{e.description}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export function AdminPage({ tab }) {
  const [ov, setOv] = useState(null)
  const [users, setUsers] = useState([])
  const [audit, setAudit] = useState([])
  const [err, setErr] = useState(null)

  useEffect(() => {
    api.getAdminMe().then(m => { if (!m.is_admin) setErr('Admin access required') }).catch(() => setErr('Admin access required'))
  }, [])
  useEffect(() => {
    if (err) return
    if (tab === 'admin-overview' || tab === 'admin-sessions') api.getAdminOverview().then(setOv).catch(e => setErr(e.message))
    if (tab === 'admin-users' || tab === 'admin-sessions') api.getAdminUsers().then(d => setUsers(d.users || [])).catch(e => setErr(e.message))
    if (tab === 'admin-audit') api.getAdminAudit().then(d => setAudit(d.events || [])).catch(e => setErr(e.message))
  }, [tab, err])

  if (err) return <div className={card}><p className="text-red-400">{err}</p></div>

  if (tab === 'admin-overview') return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[['Users', ov?.users], ['Events', ov?.total_events], ['GitHub connections', ov?.github_connections],
          ['Success', ov?.by_status?.success], ['Failures', ov?.by_status?.failure]].map(([l, v]) => (
          <div key={l} className={card}><div className="text-2xl font-semibold text-white">{v ?? '…'}</div><div className="text-xs text-slate-400 mt-1">{l}</div></div>
        ))}
      </div>
      <div className={card}><h3 className="text-sm font-medium text-white mb-2">Platform events by status</h3>
        <pre className="text-xs text-slate-400">{JSON.stringify(ov?.by_status || {}, null, 2)}</pre></div>
    </div>
  )

  if (tab === 'admin-users' || tab === 'admin-sessions') return (
    <div className={`${card} overflow-x-auto`}>
      <table className="w-full">
        <thead><tr><th className={th}>Session</th><th className={th}>Role</th><th className={th}>GitHub</th>
          <th className={th}>Events</th><th className={th}>Created</th><th className={th}>Last seen</th><th className={th}></th></tr></thead>
        <tbody>
          {users.map(u => (
            <tr key={u.id} className="hover:bg-slate-800/40">
              <td className={`${td} font-mono text-[12px]`}>{u.session}</td>
              <td className={td}><span className={`px-2 py-0.5 rounded-full text-[11px] ${u.role === 'ADMIN' ? 'bg-purple-500/15 text-purple-400' : 'bg-slate-500/15 text-slate-400'}`}>{u.role}</span></td>
              <td className={td}>{u.github_connected ? '✓' : '—'}</td>
              <td className={td}>{u.event_count}</td>
              <td className={`${td} text-slate-400`}>{u.created_at?.slice(0, 10)}</td>
              <td className={`${td} text-slate-400`}>{u.last_seen_at?.slice(0, 16).replace('T', ' ') || '—'}</td>
              <td className={td}>
                <button onClick={() => api.adminDisableUser(u.id, !u.disabled).then(() => api.getAdminUsers().then(d => setUsers(d.users || [])))}
                  className={`text-[12px] px-2 py-1 rounded ${u.disabled ? 'bg-emerald-600/30 text-emerald-400' : 'bg-red-600/20 text-red-400'}`}>
                  {u.disabled ? 'Enable' : 'Disable'}
                </button>
              </td>
            </tr>
          ))}
          {!users.length && <tr><td colSpan={7} className={`${td} text-center text-slate-500 py-8`}>No users recorded yet.</td></tr>}
        </tbody>
      </table>
    </div>
  )

  // admin-audit
  return (
    <div className={`${card} overflow-x-auto`}>
      <table className="w-full">
        <thead><tr><th className={th}>Time</th><th className={th}>Admin</th><th className={th}>Action</th><th className={th}>Target</th><th className={th}>Details</th></tr></thead>
        <tbody>
          {audit.map(e => (
            <tr key={e.id} className="hover:bg-slate-800/40">
              <td className={`${td} text-slate-400 whitespace-nowrap`}>{e.created_at?.slice(0, 19).replace('T', ' ')}</td>
              <td className={`${td} font-mono text-[12px] text-slate-400`}>{e.admin}</td>
              <td className={`${td} text-blue-300`}>{e.action}</td>
              <td className={`${td} text-slate-400`}>{e.target || '—'}</td>
              <td className={`${td} text-slate-400 max-w-xs truncate`}>{e.details || '—'}</td>
            </tr>
          ))}
          {!audit.length && <tr><td colSpan={5} className={`${td} text-center text-slate-500 py-8`}>No admin actions recorded.</td></tr>}
        </tbody>
      </table>
    </div>
  )
}

export function ComingSoon({ title }) {
  return <div className={card}><h2 className="text-lg font-medium text-white mb-2">{title}</h2>
    <p className="text-slate-400 text-sm">This view is marked <span className="text-yellow-400">Coming Soon</span>. Existing functionality remains available under its original page.</p></div>
}

// ---------- Repository Journey ----------
export function RepoJourney() {
  const [repos, setRepos] = useState([])
  const [sel, setSel] = useState('')
  const [events, setEvents] = useState([])
  const [err, setErr] = useState(null)
  const [detail, setDetail] = useState(null)

  useEffect(() => { api.getRepos().then(d => {
      const seen = new Map()
      ;(d.repos || []).forEach(r => {
        const m = (r.repository_url || '').match(/github\.com\/([^/]+)\/([^/?#]+)/)
        const key = m ? `${m[1]}/${m[2]}`.toLowerCase() : (r.repository_name || r.repository_url || '').toLowerCase()
        const prev = seen.get(key)
        if (!prev || (r.repository_name && !prev.repository_name)) seen.set(key, { ...r, repository_name: r.repository_name || key.split('/').pop() })
        else if (!prev.repository_url && r.repository_url) prev.repository_url = r.repository_url
      })
      setRepos([...seen.values()])
    }).catch(() => {}) }, [])
  useEffect(() => {
    if (!sel) { setEvents([]); return }
    api.getActivity({ repository_url: sel, page_size: 200 })
      .then(d => setEvents(d.events || [])).catch(e => setErr(e.message))
  }, [sel])

  // group events by operation_id preserving chronological order
  const ops = []
  const seen = {}
  ;[...events].reverse().forEach(e => {
    const k = e.operation_id
    if (!seen[k]) { seen[k] = []; ops.push(seen[k]) }
    seen[k].push(e)
  })

  return (
    <div className="space-y-4">
      <div className={card}>
        <Select label="Select repository" value={sel} onChange={e => setSel(e.target.value)}>
          <option value="">— choose a repository —</option>
          {repos.map(r => <option key={r.repository_url} value={r.repository_url}>{r.repository_name} ({r.event_count} events)</option>)}
        </Select>
        {!repos.length && <p className="text-xs text-slate-500 mt-2">No repository activity yet — analyze a repository first.</p>}
      </div>
      {err && <div className={card}><p className="text-red-400">{err}</p></div>}
      {sel && ops.map((op, i) => (
        <div key={i} className={card}>
          <div className="flex items-center gap-2 mb-2">
            <span className="text-xs font-mono text-slate-500">op {op[0].operation_id.slice(0, 8)}</span>
            <span className="text-xs text-slate-500">{op[0].created_at?.slice(0, 19).replace('T', ' ')}</span>
          </div>
          <div className="space-y-1">
            {op.map(e => (
              <button key={e.id} onClick={() => api.getActivityDetail(e.event_id).then(d => setDetail(d.event))}
                className="w-full flex items-center gap-2 py-1.5 px-2 rounded hover:bg-slate-800/50 text-left">
                <StatusBadge s={e.status} />
                <span className="font-mono text-[12px] text-blue-300 w-52 truncate">{e.event_type}</span>
                <span className="text-[13px] text-slate-300 flex-1 truncate">{e.description}</span>
                {e.duration_ms != null && <span className="text-[11px] text-slate-500">{e.duration_ms}ms</span>}
              </button>
            ))}
          </div>
        </div>
      ))}
      {sel && !ops.length && !err && <div className={card}><EmptyState icon="⇉" title="No events for this repository" hint="Run an analysis or modification to generate journey events." /></div>}
      {detail && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50" onClick={() => setDetail(null)}>
          <div className={`${card} max-w-2xl w-full max-h-[80vh] overflow-y-auto`} onClick={e => e.stopPropagation()}>
            <div className="flex justify-between items-start mb-3">
              <h3 className="font-semibold text-white">{detail.event_type}</h3>
              <button onClick={() => setDetail(null)} className="text-slate-400 hover:text-white">✕</button>
            </div>
            <div className="grid grid-cols-2 gap-2 text-[13px] mb-3">
              {[['Status', <StatusBadge key="s" s={detail.status} />], ['Category', detail.category],
                ['Operation', detail.operation_id], ['Repository', detail.repository_name || detail.repository_url],
                ['Branch', detail.branch], ['Duration', detail.duration_ms != null ? `${detail.duration_ms}ms` : '—'],
                ['Actor', detail.actor || '—'], ['Time', detail.created_at], ['Error', detail.error || '—']].map(([k, v]) => (
                <div key={k} className="bg-slate-900/50 rounded p-2"><div className="text-[11px] text-slate-500">{k}</div><div className="text-slate-200 break-all">{v}</div></div>
              ))}
            </div>
            <p className="text-[13px] text-slate-300">{detail.description}</p>
          </div>
        </div>
      )}
    </div>
  )
}

// ---------- Commit & Rollback History ----------
const COMMIT_STATUS = {
  PUSHED: { tone: 'green', label: 'Committed' },
  COMMITTED: { tone: 'green', label: 'Committed' },
  ROLLED_BACK: { tone: 'cyan', label: 'Rolled back' },
  FAILED: { tone: 'red', label: 'Failed' },
  PENDING: { tone: 'amber', label: 'Pending' },
}

export function CommitHistoryPage() {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(null)
  const [confirm, setConfirm] = useState(null)
  const load = () => api.getCommitHistory().then(setData).catch(e => setErr(e.message))
  useEffect(() => { load() }, [])
  const doRollback = (c) => {
    setBusy(c.commit_id)
    api.rollbackCommit(c.commit_id, false)
      .then(() => { setConfirm(null); load() })
      .catch(e => setErr(e.message))
      .finally(() => setBusy(null))
  }
  if (err && !data) return <Card className="p-6"><p className="text-red-400">{err} — protected endpoints need the API key set in the top bar.</p></Card>
  if (!data) return <Card className="p-6"><Skeleton lines={4} /></Card>
  const commits = data.commits || []
  return (
    <div className="space-y-5">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Commit History</h1>
          <p className="text-sm text-slate-400 mt-1">{data.total_count ?? commits.length} recorded commits — rollback creates a git revert, never a push</p>
        </div>
        <Button variant="ghost" size="sm" onClick={load}>Refresh</Button>
      </div>
      {err && <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2 text-sm text-red-300">{err}</div>}
      {!commits.length ? (
        <Card><EmptyState icon="⑂" title="No commits recorded" hint="Approved AI modifications committed via TELEBOT will appear here." /></Card>
      ) : (
        <div className="relative pl-6 space-y-3 before:absolute before:left-2 before:top-2 before:bottom-2 before:w-px before:bg-slate-800">
          {commits.map(c => {
            const st = COMMIT_STATUS[c.status] || { tone: 'slate', label: c.status || 'Unknown' }
            return (
              <Card key={c.commit_id} className="relative p-4">
                <span className="absolute -left-[22px] top-5 w-3 h-3 rounded-full border-2 border-[#0b0f17]"
                  style={{ background: st.tone === 'green' ? '#22c55e' : st.tone === 'cyan' ? '#22d3ee' : st.tone === 'red' ? '#ef4444' : st.tone === 'amber' ? '#eab308' : '#64748b' }} />
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={st.tone}>{st.label}</Badge>
                  <span className="font-mono text-xs text-slate-400">{c.commit_id}</span>
                  <span className="ml-auto text-[11px] text-slate-500">{(c.timestamp || '').slice(0, 19).replace('T', ' ')}</span>
                </div>
                <p className="text-sm text-slate-200 mt-2 truncate" title={c.message}>{c.message || '(no message)'}</p>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-2 text-xs text-slate-500">
                  <span className="truncate max-w-56">{c.repository_url}</span>
                  <span>branch: {c.branch || '—'}</span>
                  <span>pushed: {c.pushed_at ? 'yes' : 'no'}</span>
                </div>
                {c.status !== 'ROLLED_BACK' && c.status !== 'FAILED' && (
                  <div className="mt-3">
                    <Button variant="danger" size="sm" disabled={busy === c.commit_id} onClick={() => setConfirm(c)}>
                      {busy === c.commit_id ? 'Rolling back…' : 'Rollback'}
                    </Button>
                  </div>
                )}
              </Card>
            )
          })}
        </div>
      )}
      <ConfirmDialog
        open={!!confirm}
        danger
        title="Rollback this commit?"
        body={confirm ? `This creates a git revert for ${confirm.commit_id} in ${confirm.repository_url} on branch ${confirm.branch || 'default'}. It does NOT push to GitHub. The revert commit will be recorded in history.` : ''}
        confirmLabel="Rollback"
        onCancel={() => setConfirm(null)}
        onConfirm={() => confirm && doRollback(confirm)}
      />
    </div>
  )
}

// ---------- Risk Analysis ----------
const RISK_TONE = { High: 'red', Medium: 'amber', Low: 'emerald' }
const RISK_TEXT = { High: 'text-red-400', Medium: 'text-amber-400', Low: 'text-emerald-400' }

function RiskGauge({ score, level }) {
  const pct = Math.max(0, Math.min(100, score || 0))
  const color = level === 'High' ? '#ef4444' : level === 'Medium' ? '#eab308' : '#22c55e'
  const R = 52, C = 2 * Math.PI * R
  return (
    <div className="flex flex-col items-center">
      <svg width="140" height="140" viewBox="0 0 140 140">
        <circle cx="70" cy="70" r={R} fill="none" stroke="#1e2637" strokeWidth="12" />
        <circle cx="70" cy="70" r={R} fill="none" stroke={color} strokeWidth="12" strokeLinecap="round"
          strokeDasharray={C} strokeDashoffset={C * (1 - pct / 100)}
          transform="rotate(-90 70 70)" className="transition-all duration-700" />
        <text x="70" y="66" textAnchor="middle" fill="#e2e8f0" fontSize="26" fontWeight="700">{score}</text>
        <text x="70" y="86" textAnchor="middle" fill="#64748b" fontSize="11">RISK SCORE</text>
      </svg>
      <Badge tone={RISK_TONE[level] || 'slate'} className="mt-1">{level || 'Unknown'} risk</Badge>
    </div>
  )
}

export function RiskPage() {
  const [repo, setRepo] = useState('')
  const [change, setChange] = useState('')
  const [files, setFiles] = useState('')
  const [result, setResult] = useState(null)
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const fileList = files.split(',').map(f => f.trim()).filter(Boolean)
  const run = async () => {
    setBusy(true); setErr(null); setResult(null)
    try {
      const r = await api.analyzeRisk(repo, change, fileList)
      setResult(r)
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight">Risk Assessment</h1>
        <p className="text-sm text-slate-400 mt-1">Heuristic change-risk analysis — not a verified vulnerability scan</p>
      </div>
      <Card className="p-5">
        <h3 className="text-sm font-medium text-white mb-3">Change request</h3>
        <div className="space-y-2">
          <Input value={repo} onChange={e => setRepo(e.target.value)} placeholder="Repository URL (e.g. https://github.com/owner/repo)" />
          <Textarea value={change} onChange={e => setChange(e.target.value)} rows={2} placeholder="Describe the proposed change" />
          <Input value={files} onChange={e => setFiles(e.target.value)} placeholder="Affected files (comma separated, optional)" />
          <Button onClick={run} disabled={busy || !repo || !change}>
            {busy ? 'Analyzing…' : 'Analyze Risk'}
          </Button>
        </div>
        {err && <p className="text-red-400 text-sm mt-2">{err}</p>}
        {!result && !busy && !err && (
          <EmptyState icon="⚠" title="No assessment yet" hint="Enter a repository and change description to compute a risk score." />
        )}
      </Card>
      {result && (
        <div className="grid lg:grid-cols-3 gap-4">
          <Card className="p-5 flex flex-col items-center justify-center">
            <RiskGauge score={result.risk_score} level={result.risk_level} />
            <p className="text-xs text-slate-500 mt-3 text-center">{result.affected_files_count ?? fileList.length} affected file(s)</p>
          </Card>
          <Card className="p-5 lg:col-span-2">
            <h3 className="text-sm font-medium text-white mb-2">Risk factors</h3>
            <p className={`text-lg font-semibold ${RISK_TEXT[result.risk_level] || 'text-slate-200'} mb-3`}>{result.risk_level} risk</p>
            <div className="space-y-2">
              {(result.reasons || []).map((r, i) => (
                <div key={i} className="flex items-start gap-2 text-[13px] text-slate-300 bg-slate-800/40 rounded-lg px-3 py-2">
                  <span className={`mt-0.5 ${result.risk_level === 'High' ? 'text-red-400' : result.risk_level === 'Medium' ? 'text-amber-400' : 'text-emerald-400'}`}>●</span>
                  {r}
                </div>
              ))}
              {!(result.reasons || []).length && <p className="text-slate-500 text-sm">No specific risk factors reported.</p>}
            </div>
            {result.recommendation && (
              <div className="mt-4 rounded-lg border border-blue-500/30 bg-blue-500/10 p-3">
                <p className="text-xs uppercase tracking-wide text-blue-300 font-semibold mb-1">Recommendation</p>
                <p className="text-sm text-slate-200">{result.recommendation}</p>
              </div>
            )}
          </Card>
        </div>
      )}
      {result && fileList.length > 0 && (
        <Card className="p-5">
          <h3 className="text-sm font-medium text-white mb-3">Affected files</h3>
          <div className="flex flex-wrap gap-2">
            {fileList.map(f => <Badge key={f} tone="slate" className="font-mono">{f}</Badge>)}
          </div>
        </Card>
      )}
    </div>
  )
}
