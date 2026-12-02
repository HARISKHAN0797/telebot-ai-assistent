// DEMO views — render the illustrative dataset from demoData.js.
// Used instead of live pages when Demo Mode is ON. Clearly labelled DEMO.
import { useState } from 'react'
import { card, th, td, StatusBadge } from './pages'
import { DEMO_REPOS, DEMO_EVENTS, DEMO_COMMITS, DEMO_AI_MODS, DEMO_VALIDATIONS,
         DEMO_TELEGRAM, DEMO_RISK, DEMO_STATS } from './demoData'

const DEMO_TAG = <span className="ml-2 px-1.5 py-0.5 rounded bg-yellow-500/20 text-yellow-400 text-[10px] font-semibold align-middle">DEMO</span>

export function DemoOverview() {
  const cards = [
    ['Repositories', DEMO_STATS.repositories], ['Total events', DEMO_STATS.total_events],
    ['Success', DEMO_STATS.by_status.success], ['Failures', DEMO_STATS.by_status.failure],
    ['Running', DEMO_STATS.by_status.running], ['Pending', DEMO_STATS.by_status.pending],
  ]
  const maxCat = Math.max(...Object.values(DEMO_STATS.by_category))
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
        {cards.map(([l, v]) => <div key={l} className={card}><div className="text-2xl font-semibold text-white">{v}</div><div className="text-xs text-slate-400 mt-1">{l}</div></div>)}
      </div>
      <div className="grid md:grid-cols-2 gap-4">
        <div className={card}>
          <h3 className="text-sm font-medium text-white mb-3">Events by category {DEMO_TAG}</h3>
          {Object.entries(DEMO_STATS.by_category).map(([k, v]) => (
            <div key={k} className="flex items-center gap-2 mb-1.5 text-[13px]">
              <span className="w-28 text-slate-400 capitalize">{k.replace('_', ' ')}</span>
              <div className="flex-1 h-2 bg-slate-800 rounded-full"><div className="h-2 bg-cyan-500 rounded-full" style={{ width: `${v / maxCat * 100}%` }} /></div>
              <span className="w-8 text-right text-slate-300">{v}</span>
            </div>
          ))}
        </div>
        <div className={card}>
          <h3 className="text-sm font-medium text-white mb-3">Connected repositories {DEMO_TAG}</h3>
          {DEMO_REPOS.map(r => (
            <div key={r.repository_url} className="flex items-center gap-2 py-1.5 border-b border-slate-800/40 last:border-0">
              <span className={`w-2 h-2 rounded-full ${r.private ? 'bg-purple-400' : 'bg-emerald-400'}`} />
              <span className="text-[13px] text-slate-200 flex-1 truncate">{r.repository_name}</span>
              <span className="text-[11px] text-slate-500">{r.language} · {r.private ? 'private' : 'public'} · {r.events} events</span>
            </div>
          ))}
        </div>
      </div>
      <div className={card}>
        <h3 className="text-sm font-medium text-white mb-3">Recent activity {DEMO_TAG}</h3>
        {[...DEMO_EVENTS].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 8).map(e => (
          <div key={e.id} className="flex items-center gap-2 py-1 text-[13px] border-b border-slate-800/40 last:border-0">
            <StatusBadge s={e.status} /><span className="truncate text-slate-300 flex-1">{e.description}</span>
            <span className="text-slate-500 text-[11px]">{e.created_at.slice(5, 16).replace('T', ' ')}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

export function DemoActivity({ title }) {
  const [q, setQ] = useState('')
  const [cat, setCat] = useState('')
  const [status, setStatus] = useState('')
  const [detail, setDetail] = useState(null)
  const filtered = DEMO_EVENTS.filter(e =>
    (!cat || e.category === cat) && (!status || e.status === status) &&
    (!q || (e.description + e.event_type + (e.repository_name || '')).toLowerCase().includes(q.toLowerCase())))
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 items-center">
        <span className="text-yellow-400 text-xs font-semibold">DEMO DATA{title ? ` — ${title}` : ''}</span>
        <select value={cat} onChange={e => setCat(e.target.value)} className="bg-[#111a2e] border border-slate-700 rounded-md px-2 py-1.5 text-sm">
          <option value="">All categories</option>
          {['github', 'repository', 'ai', 'security', 'validation', 'version_control', 'telegram', 'system'].map(c => <option key={c} value={c}>{c}</option>)}
        </select>
        <select value={status} onChange={e => setStatus(e.target.value)} className="bg-[#111a2e] border border-slate-700 rounded-md px-2 py-1.5 text-sm">
          <option value="">All statuses</option>
          {['success', 'failure', 'running', 'pending', 'info'].map(s => <option key={s} value={s}>{s}</option>)}
        </select>
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search…" className="bg-[#111a2e] border border-slate-700 rounded-md px-2 py-1.5 text-sm flex-1 min-w-40" />
        <span className="text-xs text-slate-500">{filtered.length} events</span>
      </div>
      <div className={`${card} overflow-x-auto`}>
        <table className="w-full">
          <thead><tr><th className={th}>Status</th><th className={th}>Category</th><th className={th}>Event</th><th className={th}>Repository</th><th className={th}>Description</th><th className={th}>Time</th></tr></thead>
          <tbody>
            {filtered.slice(0, 60).map(e => (
              <tr key={e.id} onClick={() => setDetail(e)} className="hover:bg-slate-800/40 cursor-pointer">
                <td className={td}><StatusBadge s={e.status} /></td>
                <td className={`${td} capitalize text-slate-400`}>{e.category}</td>
                <td className={`${td} font-mono text-[12px] text-blue-300`}>{e.event_type}</td>
                <td className={`${td} text-slate-300 max-w-40 truncate`}>{e.repository_name || '—'}</td>
                <td className={`${td} text-slate-300 max-w-md truncate`}>{e.description}</td>
                <td className={`${td} text-slate-500 whitespace-nowrap`}>{e.created_at.slice(5, 19).replace('T', ' ')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {detail && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50" onClick={() => setDetail(null)}>
          <div className={`${card} max-w-2xl w-full max-h-[80vh] overflow-y-auto`} onClick={e => e.stopPropagation()}>
            <div className="flex justify-between items-start mb-3">
              <h3 className="font-semibold text-white">{detail.event_type} {DEMO_TAG}</h3>
              <button onClick={() => setDetail(null)} className="text-slate-400 hover:text-white">✕</button>
            </div>
            <div className="grid grid-cols-2 gap-2 text-[13px] mb-3">
              {[['Status', <StatusBadge key="s" s={detail.status} />], ['Category', detail.category], ['Operation', detail.operation_id],
                ['Repository', detail.repository_name || '—'], ['Branch', detail.branch], ['Duration', `${detail.duration_ms}ms`],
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

export function DemoJourney() {
  const [sel, setSel] = useState(DEMO_REPOS[0].repository_url)
  const repo = DEMO_REPOS.find(r => r.repository_url === sel)
  const ops = {}
  DEMO_EVENTS.filter(e => e.repository_url === sel).forEach(e => {
    (ops[e.operation_id] = ops[e.operation_id] || []).push(e)
  })
  return (
    <div className="space-y-4">
      <div className={card}>
        <label className="text-xs text-slate-400">Select repository {DEMO_TAG}</label>
        <select value={sel} onChange={e => setSel(e.target.value)} className="mt-1 w-full bg-slate-900/60 border border-slate-700 rounded-md px-3 py-2 text-sm">
          {DEMO_REPOS.map(r => <option key={r.repository_url} value={r.repository_url}>{r.repository_name} ({r.events} events)</option>)}
        </select>
      </div>
      {Object.entries(ops).map(([op, evs]) => (
        <div key={op} className={card}>
          <div className="flex items-center gap-2 mb-2">
            <span className="text-xs font-mono text-slate-500">op {op.slice(-10)}</span>
            <span className="text-xs text-slate-500">{repo.repository_name}</span>
          </div>
          <div className="space-y-1">
            {[...evs].reverse().map(e => (
              <div key={e.id} className="flex items-center gap-2 py-1.5 px-2 rounded hover:bg-slate-800/50">
                <StatusBadge s={e.status} />
                <span className="font-mono text-[12px] text-blue-300 w-52 truncate">{e.event_type}</span>
                <span className="text-[13px] text-slate-300 flex-1 truncate">{e.description}</span>
                <span className="text-[11px] text-slate-500">{e.created_at.slice(5, 16).replace('T', ' ')}</span>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}

export function DemoCommits() {
  return (
    <div className={`${card} overflow-x-auto`}>
      <h3 className="text-sm font-medium text-white mb-2">{DEMO_COMMITS.length} commits {DEMO_TAG}</h3>
      <table className="w-full">
        <thead><tr><th className={th}>Commit</th><th className={th}>Repo</th><th className={th}>Branch</th><th className={th}>Status</th><th className={th}>Pushed</th><th className={th}>Time</th></tr></thead>
        <tbody>
          {DEMO_COMMITS.map(c => (
            <tr key={c.commit_id} className="hover:bg-slate-800/40">
              <td className={`${td} font-mono text-[12px]`} title={c.change_request}>{c.commit_id}</td>
              <td className={`${td} max-w-48 truncate text-slate-300`}>{c.repository_url.split('/').slice(-2).join('/')}</td>
              <td className={td}>{c.branch}</td>
              <td className={td}><StatusBadge s={c.status === 'PUSHED' ? 'success' : c.status === 'ROLLED_BACK' ? 'info' : 'pending'} /> <span className="text-[11px] text-slate-400">{c.status}</span></td>
              <td className={td}>{c.pushed_at ? 'yes' : 'no'}</td>
              <td className={`${td} text-slate-400 whitespace-nowrap`}>{c.timestamp.slice(5, 19).replace('T', ' ')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function DemoRisk() {
  const sevColor = { high: 'bg-red-500/20 text-red-400', medium: 'bg-yellow-500/20 text-yellow-400', low: 'bg-emerald-500/20 text-emerald-400' }
  return (
    <div className="space-y-4">
      <div className={card}>
        <div className="flex items-center gap-3 mb-2">
          <span className="px-3 py-1 rounded-full text-sm font-semibold bg-yellow-500/20 text-yellow-400">{DEMO_RISK.level} risk {DEMO_TAG}</span>
          <span className="text-slate-400 text-sm">score {DEMO_RISK.score} · {DEMO_RISK.findings.length} findings</span>
        </div>
        <p className="text-[11px] text-slate-600">Heuristic risk assessment — illustrative demo data, not a verified vulnerability scan.</p>
      </div>
      <div className="grid md:grid-cols-2 gap-3">
        {['high', 'medium', 'low'].map(s => {
          const f = DEMO_RISK.findings.filter(x => x.severity === s)
          return (
            <div key={s} className={card}>
              <h4 className={`text-sm font-medium capitalize mb-2 ${sevColor[s].split(' ')[1]}`}>{s} ({f.length})</h4>
              {f.map((x, i) => (
                <div key={i} className="mb-2 pb-2 border-b border-slate-800/40 last:border-0">
                  <div className="text-[13px] text-slate-200">{x.title}</div>
                  <div className="text-[11px] text-slate-500 font-mono">{x.file}</div>
                  <div className="text-[12px] text-slate-400">→ {x.rec}</div>
                </div>
              ))}
            </div>
          )
        })}
      </div>
    </div>
  )
}

export function DemoAI() {
  return (
    <div className="space-y-4">
      {DEMO_AI_MODS.map((m, i) => (
        <div key={i} className={card}>
          <div className="flex items-center gap-2 mb-2">
            <span className="text-[13px] font-medium text-white">{m.repo}</span>
            <StatusBadge s={m.status === 'completed' ? 'success' : 'failure'} />
            {m.risk && <span className="text-[11px] text-slate-400">risk: {m.risk}</span>}
            <span className="ml-auto">{DEMO_TAG}</span>
          </div>
          <p className="text-[12px] text-slate-400 mb-2">Request: {m.request}</p>
          <p className="text-[12px] text-slate-300 mb-2">{m.summary}</p>
          {m.files && <p className="text-[11px] text-slate-500 mb-2">Files: {m.files.join(', ')}</p>}
          {m.diff && (
            <pre className="bg-slate-950 border border-slate-800 rounded-md p-3 text-[11px] text-emerald-300/90 overflow-x-auto whitespace-pre">{m.diff}</pre>
          )}
        </div>
      ))}
    </div>
  )
}

export function DemoValidation() {
  const color = { READY: 'bg-emerald-500/20 text-emerald-400', REVIEW: 'bg-yellow-500/20 text-yellow-400', BLOCKED: 'bg-red-500/20 text-red-400' }
  return (
    <div className="space-y-3">
      {DEMO_VALIDATIONS.map((v, i) => (
        <div key={i} className={card}>
          <div className="flex items-center gap-3 mb-1">
            <span className="text-[13px] font-medium text-white">{v.repo}</span>
            <span className={`px-2 py-0.5 rounded-full text-[11px] ${color[v.overall]}`}>{v.overall}</span>
            <span className="text-[11px] text-slate-500">{v.time.slice(5, 16).replace('T', ' ')}</span>
            <span className="ml-auto">{DEMO_TAG}</span>
          </div>
          <div className="text-[12px] text-slate-400">
            syntax: <b className={v.syntax === 'PASS' ? 'text-emerald-400' : 'text-red-400'}>{v.syntax}</b> ·
            validation: <b className={v.validation === 'PASS' ? 'text-emerald-400' : 'text-red-400'}>{v.validation}</b> · {v.files} files
          </div>
          {(v.issues || []).map((x, j) => <p key={j} className="text-[12px] text-red-400/80 mt-1">⚠ {x}</p>)}
        </div>
      ))}
    </div>
  )
}

export function DemoTelegram() {
  return (
    <div className={`${card} overflow-x-auto`}>
      <h3 className="text-sm font-medium text-white mb-2">Telegram command history {DEMO_TAG}</h3>
      <table className="w-full">
        <thead><tr><th className={th}>User</th><th className={th}>Command</th><th className={th}>Status</th><th className={th}>Time</th></tr></thead>
        <tbody>
          {DEMO_TELEGRAM.map((t, i) => (
            <tr key={i} className="hover:bg-slate-800/40">
              <td className={`${td} text-slate-300`}>{t.user}</td>
              <td className={`${td} font-mono text-[12px] text-blue-300`}>{t.command}</td>
              <td className={td}><StatusBadge s={t.status === 'success' ? 'success' : 'failure'} />{t.error && <span className="text-[11px] text-red-400 ml-1">{t.error}</span>}</td>
              <td className={`${td} text-slate-400 whitespace-nowrap`}>{t.time.slice(5, 16).replace('T', ' ')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function DemoAdmin() {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[['Users', '3'], ['Sessions', '5'], ['GitHub connections', '4'], ['Platform events', String(DEMO_STATS.total_events)],
          ['Success ops', String(DEMO_STATS.by_status.success)], ['Failed ops', String(DEMO_STATS.by_status.failure)],
          ['AI requests', '12'], ['Commits', String(DEMO_COMMITS.length)]].map(([l, v]) => (
          <div key={l} className={card}><div className="text-2xl font-semibold text-white">{v}</div><div className="text-xs text-slate-400 mt-1">{l}</div></div>
        ))}
      </div>
      <div className={card}>
        <h3 className="text-sm font-medium text-white mb-2">Demo users {DEMO_TAG}</h3>
        <table className="w-full">
          <thead><tr><th className={th}>Session</th><th className={th}>Role</th><th className={th}>GitHub</th><th className={th}>Events</th></tr></thead>
          <tbody>
            {[['demo-session-001', 'ADMIN', 'yes', '41'], ['demo-session-002', 'USER', 'yes', '28'], ['demo-session-003', 'USER', 'no', '9']].map(u => (
              <tr key={u[0]}><td className={`${td} font-mono text-[12px]`}>{u[0]}</td>
                <td className={td}><span className={`px-2 py-0.5 rounded-full text-[11px] ${u[1] === 'ADMIN' ? 'bg-purple-500/15 text-purple-400' : 'bg-slate-500/15 text-slate-400'}`}>{u[1]}</span></td>
                <td className={td}>{u[2]}</td><td className={td}>{u[3]}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
