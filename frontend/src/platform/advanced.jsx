import { useState, useEffect } from 'react'
import { api } from '../services/api'
import { card, th, td, StatusBadge } from './pages'
import { EmptyState, Skeleton, Badge, Input, Button } from '../components/ui.jsx'

function Loading({ lines = 3 }) { return <div className={card}><Skeleton lines={lines} /></div> }

function useEndpoint(path, params = {}) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(true)
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString()
  useEffect(() => {
    setBusy(true)
    fetch(`http://localhost:8000${path}${qs ? '?' + qs : ''}`, { credentials: 'include' })
      .then(r => r.json())
      .then(d => { setData(d); setErr(d.detail || null); setBusy(false) })
      .catch(e => { setErr(e.message); setBusy(false) })
  }, [path, qs])
  return { data, err, busy }
}

const REPO = 'https://github.com/bottlepy/bottle'

export function NotificationsPage() {
  const { data, err } = useEndpoint('/api/advanced/notifications')
  const items = data?.notifications || []
  if (busy) return <Loading lines={4} />
  return (
    <div className="space-y-3">
      {err && <div className={card}><p className="text-red-400">{err}</p></div>}
      <div className={`${card} divide-y divide-slate-800/50`}>
        {items.map(n => (
          <div key={n.id} className="flex items-start gap-3 py-2.5">
            <span className={`mt-1 w-2 h-2 rounded-full shrink-0 ${n.is_unread ? 'bg-blue-400' : 'bg-slate-600'}`} />
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2">
                <StatusBadge s={n.severity === 'error' ? 'failure' : 'success'} />
                <span className="text-[12px] font-mono text-blue-300">{n.event_type}</span>
                <span className="text-[11px] text-slate-500 ml-auto">{n.created_at?.slice(5, 16).replace('T', ' ')}</span>
              </div>
              <p className="text-[13px] text-slate-300 mt-0.5">{n.description}</p>
              {n.repository_name && <p className="text-[11px] text-slate-500">{n.repository_name}</p>}
            </div>
          </div>
        ))}
        {!items.length && !err && <div className={card}><EmptyState icon="◍" title="No notifications" hint="New platform events will appear here." /></div>}
      </div>
    </div>
  )
}

export function FailuresPage() {
  const { data, err } = useEndpoint('/api/advanced/failures')
  const items = data?.failures || []
  if (busy) return <Loading lines={4} />
  return (
    <div className="space-y-3">
      {err && <div className={card}><p className="text-red-400">{err}</p></div>}
      {items.map(f => (
        <div key={f.id} className={card}>
          <div className="flex items-center gap-2 mb-1">
            <StatusBadge s="failure" />
            <span className="font-mono text-[12px] text-blue-300">{f.event_type}</span>
            <span className="px-2 py-0.5 rounded bg-red-500/15 text-red-400 text-[11px]">{f.root_cause_category} ({f.root_cause_confidence})</span>
            <span className="text-[11px] text-slate-500 ml-auto">{f.created_at?.slice(5, 16).replace('T', ' ')}</span>
          </div>
          <p className="text-[13px] text-slate-300">{f.description}</p>
          {f.error && <p className="text-[12px] text-red-400/80 mt-1">Error: {f.error}</p>}
          <p className="text-[12px] text-slate-400 mt-1">→ {f.suggestion}</p>
          <p className="text-[10px] text-slate-600 mt-1">{f.related_event_count} related events in operation {f.operation_id?.slice(0, 8)}</p>
        </div>
      ))}
      {!items.length && !err && <div className={card}><EmptyState icon="⚑" title="No failures recorded" hint="Failed operations will be investigated and listed here." /></div>}
    </div>
  )
}

export function AnalyticsPage() {
  const { data, err } = useEndpoint('/api/advanced/analytics', { days: 30 })
  const ai = useEndpoint('/api/advanced/ai-usage', { days: 30 })
  const sec = useEndpoint('/api/advanced/security-trends', { days: 30 })
  const maxDay = Math.max(1, ...(data?.by_day || []).map(d => d.count))
  return (
    <div className="space-y-4">
      {err && <div className={card}><p className="text-red-400">{err}</p></div>}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[['Events (30d)', data?.total_events], ['Success rate', data?.success_rate != null ? data.success_rate + '%' : '—'],
          ['Avg duration', data?.avg_duration_ms != null ? data.avg_duration_ms + 'ms' : '—'],
          ['AI requests', ai.data?.requests]].map(([l, v]) => (
          <div key={l} className={card}><div className="text-xl font-semibold text-white">{v ?? '…'}</div><div className="text-xs text-slate-400 mt-1">{l}</div></div>
        ))}
      </div>
      <div className="grid md:grid-cols-2 gap-4">
        <div className={card}>
          <h3 className="text-sm font-medium text-white mb-3">Events per day</h3>
          <div className="flex items-end gap-1 h-28">
            {(data?.by_day || []).map(d => (
              <div key={d.date} className="flex-1 bg-blue-500/60 rounded-t hover:bg-blue-400" style={{ height: `${d.count / maxDay * 100}%` }} title={`${d.date}: ${d.count}`} />
            ))}
            {!(data?.by_day || []).length && <p className="text-slate-500 text-sm">No data.</p>}
          </div>
        </div>
        <div className={card}>
          <h3 className="text-sm font-medium text-white mb-2">AI usage</h3>
          <div className="text-[13px] text-slate-300 space-y-1">
            <div>Requests: <b>{ai.data?.requests ?? '…'}</b> · success {ai.data?.successful} · failed {ai.data?.failed} · quota errors {ai.data?.quota_errors}</div>
            <div className="text-slate-500">Tokens: {ai.data?.token_usage}</div>
            <div className="text-slate-500">Cost: {ai.data?.estimated_cost}</div>
          </div>
          <h3 className="text-sm font-medium text-white mt-4 mb-2">Security events</h3>
          <div className="text-[12px] text-slate-400">{sec.data?.events?.length ?? '…'} events — heuristic findings, not verified vulnerabilities.</div>
        </div>
      </div>
    </div>
  )
}

function DependencyGraph({ repo }) {
  const [files, setFiles] = useState("")
  const [sel, setSel] = useState(null)
  const [query, setQuery] = useState("")
  const qs = `repo_url=${encodeURIComponent(repo)}&files=${encodeURIComponent(files)}`
  const { data, busy } = useEndpoint("/api/advanced/graph", { repo_url: repo, files })
  const nodes = data?.nodes || []
  const edges = data?.edges || []
  const filtered = query ? nodes.filter(n => n.path.toLowerCase().includes(query.toLowerCase())) : nodes
  const shown = new Set(filtered.map(n => n.id))
  const W = 800, H = 480, cx = W / 2, cy = H / 2, R = Math.min(W, H) / 2 - 60
  const pos = {}
  filtered.forEach((n, i) => {
    const a = (i / Math.max(1, filtered.length)) * Math.PI * 2 - Math.PI / 2
    pos[n.id] = [cx + R * Math.cos(a), cy + R * Math.sin(a)]
  })
  return (
    <div className={card}>
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <h3 className="text-sm font-medium text-white">Dependency graph (real AST edges)</h3>
        <input value={files} onChange={e => setFiles(e.target.value)} placeholder="highlight files (comma-sep)"
          className="ml-auto bg-slate-900/60 border border-slate-700 rounded px-2 py-1 text-[12px] w-56" />
        <input value={query} onChange={e => setQuery(e.target.value)} placeholder="search file…"
          className="bg-slate-900/60 border border-slate-700 rounded px-2 py-1 text-[12px] w-40" />
      </div>
      {busy && <p className="text-slate-500 text-sm">Loading graph…</p>}
      {data?.success && (
        <div className="grid md:grid-cols-[1fr_220px] gap-3">
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full bg-slate-950/60 rounded">
            {edges.filter(e => shown.has(e.from) && shown.has(e.to)).map((e, i) => {
              const [x1, y1] = pos[e.from] || [0, 0]; const [x2, y2] = pos[e.to] || [0, 0]
              return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#334155" strokeWidth="1" markerEnd="url(#arr)" />
            })}
            <defs><marker id="arr" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
              <path d="M0,0 L8,4 L0,8 z" fill="#475569" /></marker></defs>
            {filtered.map(n => {
              const [x, y] = pos[n.id]
              const color = n.highlighted ? "#38bdf8" : n.is_hotspot ? "#fbbf24" : n.is_isolated ? "#64748b" : "#818cf8"
              return <g key={n.id} onClick={() => setSel(n)} className="cursor-pointer">
                <circle cx={x} cy={y} r={n.is_hotspot ? 9 : 6} fill={color} opacity={n.highlighted ? 1 : 0.75} />
                <text x={x} y={y + 18} textAnchor="middle" fontSize="9" fill="#94a3b8" fontFamily="monospace">
                  {n.label.length > 22 ? n.label.slice(0, 20) + "…" : n.label}</text>
              </g>
            })}
          </svg>
          <div className="text-[12px] text-slate-300 space-y-1">
            {sel ? (<>
              <div className="font-mono text-blue-300 break-all">{sel.path}</div>
              <div>{sel.lines} lines · {sel.functions} functions</div>
              <div>{sel.is_hotspot ? "Hotspot (depended on)" : ""}{sel.is_isolated ? " Isolated" : ""}</div>
              <div className="text-slate-500">{edges.filter(e => e.from === sel.id || e.to === sel.id).length} edges</div>
              <button onClick={() => setSel(null)} className="text-slate-500 underline">clear</button>
            </>) : <p className="text-slate-500">Click a node for details. Blue = impacted by selected files, amber = hotspot, gray = isolated.</p>}
            <div className="pt-2 text-slate-500">{data.nodes.length} nodes · {data.edges.length} edges · {data.cycles.length} cycles</div>
          </div>
        </div>
      )}
    </div>
  )
}

export function IntelligencePage() {
  const [repo, setRepo] = useState(REPO)
  const [go, setGo] = useState(REPO)
  const { data, err, busy } = useEndpoint('/api/advanced/intelligence', { repo_url: go })
  const impact = useEndpoint('/api/advanced/impact', { repo_url: go, files: 'bottle.py' })
  const arch = useEndpoint('/api/advanced/architecture', { repo_url: go })
  const rev = useEndpoint('/api/advanced/review', { repo_url: go })
  return (
    <div className="space-y-4">
      <div className={`${card} flex gap-2`}>
        <input value={repo} onChange={e => setRepo(e.target.value)} className="flex-1 bg-slate-900/60 border border-slate-700 rounded-md px-3 py-2 text-sm" />
        <button onClick={() => setGo(repo)} className="px-4 py-2 rounded-md bg-blue-600 text-sm text-white">Analyze</button>
      </div>
      {busy && <div className={card}><p className="text-slate-400">Analyzing repository (fetches & parses Python files)…</p></div>}
      {err && <div className={card}><p className="text-red-400">{err}</p></div>}
      {data?.success && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            {[['Python files', data.scanned], ['Dependencies', data.edges.length], ['Cycles', data.cycles.length],
              ['Hotspots', data.hotspots.length], ['Isolated', data.isolated.length]].map(([l, v]) => (
              <div key={l} className={card}><div className="text-xl font-semibold text-white">{v}</div><div className="text-xs text-slate-400 mt-1">{l}</div></div>
            ))}
          </div>
          <DependencyGraph repo={go} />
          <div className="grid md:grid-cols-2 gap-4">
            <div className={card}>
              <h3 className="text-sm font-medium text-white mb-2">Impact analysis (bottle.py)</h3>
              {impact.data?.success ? (
                <div className="text-[13px] text-slate-300 space-y-1">
                  <div>Level: <b className={impact.data.impact_level === 'high' ? 'text-red-400' : impact.data.impact_level === 'medium' ? 'text-yellow-400' : 'text-emerald-400'}>{impact.data.impact_level}</b> · {impact.data.total_affected} affected files</div>
                  <div className="text-slate-400">{impact.data.recommendation}</div>
                  {(impact.data.indirect_affected || []).slice(0, 6).map(f => <div key={f} className="font-mono text-[11px] text-blue-300">{f}</div>)}
                </div>
              ) : <p className="text-slate-500 text-sm">—</p>}
            </div>
            <div className={card}>
              <h3 className="text-sm font-medium text-white mb-2">Static review (heuristic)</h3>
              {rev.data?.success ? (
                <div className="text-[13px] text-slate-300">
                  <div>Score: <b>{rev.data.score}</b>/100 · {rev.data.findings.length} findings</div>
                  <div className="text-[11px] text-slate-500 mt-1">{rev.data.note}</div>
                  {rev.data.findings.slice(0, 5).map((f, i) => (
                    <div key={i} className="mt-1 text-[12px]"><span className={f.severity === 'critical' ? 'text-red-400' : f.severity === 'warning' ? 'text-yellow-400' : 'text-slate-400'}>[{f.severity}]</span> <span className="font-mono text-[11px] text-blue-300">{f.file}:{f.line || ''}</span> {f.detail}</div>
                  ))}
                </div>
              ) : <p className="text-slate-500 text-sm">—</p>}
            </div>
          </div>
          <div className={`${card} overflow-x-auto`}>
            <h3 className="text-sm font-medium text-white mb-2">Dependency hotspots & technical debt findings</h3>
            <div className="grid md:grid-cols-2 gap-4">
              <div>
                <div className="text-xs uppercase text-slate-500 mb-1">Most depended-on files</div>
                {data.hotspots.map(h => <div key={h.file} className="text-[12px] font-mono text-slate-300 py-0.5">{h.file} <span className="text-cyan-400">← {h.dependents}</span></div>)}
                {!data.hotspots.length && <p className="text-slate-500 text-sm">None detected.</p>}
              </div>
              <div>
                <div className="text-xs uppercase text-slate-500 mb-1">Debt findings ({data.findings.length})</div>
                {data.findings.slice(0, 8).map((f, i) => (
                  <div key={i} className="text-[12px] py-0.5"><span className="font-mono text-blue-300">{f.file}:{f.line || ''}</span> <span className="text-slate-400">[{f.kind}] {f.detail}</span></div>
                ))}
                {!data.findings.length && <p className="text-slate-500 text-sm">No findings in scanned files.</p>}
              </div>
            </div>
            <p className="text-[11px] text-slate-600 mt-3">{data.unsupported_note} · {data.skipped} files skipped (size/fetch). Other languages: {(data.other_languages || []).join(', ') || 'none'}</p>
          </div>
          <div className={`${card} overflow-x-auto`}>
            <h3 className="text-sm font-medium text-white mb-2">Architecture diagram (Mermaid — real edges only)</h3>
            <pre className="text-[11px] text-cyan-300/80 bg-slate-950 rounded p-3 overflow-x-auto">{arch.data?.mermaid || '—'}</pre>
          </div>
        </>
      )}
    </div>
  )
}

function AIReviewSection() {
  const [repo, setRepo] = useState('https://github.com/pallets/click')
  const [files, setFiles] = useState('src/click/core.py')
  const [diff, setDiff] = useState('')
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const run = async () => {
    setBusy(true); setErr(null); setResult(null)
    try {
      const r = await fetch('http://localhost:8000/api/advanced/review-ai', {
        method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ repo_url: repo, files: files.split(',').map(f => f.trim()).filter(Boolean), diff_text: diff || undefined })
      })
      const d = await r.json()
      if (!r.ok) setErr(d.detail || 'Review failed')
      else setResult(d)
    } catch (e) { setErr(e.message) }
    setBusy(false)
  }
  const sevColor = { critical: 'text-red-400', warning: 'text-yellow-400', info: 'text-slate-400' }
  return (
    <div className="space-y-4">
      <div className={card}>
        <div className="grid md:grid-cols-2 gap-2">
          <input value={repo} onChange={e => setRepo(e.target.value)} placeholder="Repository URL" className="bg-slate-900/60 border border-slate-700 rounded-md px-3 py-2 text-sm" />
          <input value={files} onChange={e => setFiles(e.target.value)} placeholder="Files to review (comma-sep)" className="bg-slate-900/60 border border-slate-700 rounded-md px-3 py-2 text-sm" />
        </div>
        <textarea value={diff} onChange={e => setDiff(e.target.value)} rows={3} placeholder="Optional: paste a proposed diff to review instead of/alongside files"
          className="mt-2 w-full bg-slate-900/60 border border-slate-700 rounded-md px-3 py-2 text-sm font-mono" />
        <button onClick={run} disabled={busy} className="mt-2 px-4 py-2 rounded-md bg-blue-600 text-sm text-white disabled:opacity-50">
          {busy ? 'Reviewing…' : 'Run AI Review'}</button>
        {err && <p className="text-red-400 text-sm mt-2">{err}</p>}
      </div>
      {result && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className={card}><div className="text-2xl font-semibold text-white">{result.score ?? '—'}</div><div className="text-xs text-slate-400 mt-1">Review score</div></div>
            <div className={card}><div className="text-2xl font-semibold text-white">{result.findings?.length ?? 0}</div><div className="text-xs text-slate-400 mt-1">Findings</div></div>
            <div className={card}><div className="text-sm font-medium text-blue-300 pt-1">{result.review_type === 'ai_generated' ? 'AI-generated' : 'Static fallback'}</div><div className="text-xs text-slate-400 mt-1">{result.provider || ''} {result.model || ''}</div></div>
            <div className={card}><div className="text-sm text-slate-300 pt-1">{result.severity_counts ? Object.entries(result.severity_counts).map(([k, v]) => `${k}:${v}`).join(' · ') : '—'}</div><div className="text-xs text-slate-400 mt-1">By severity</div></div>
          </div>
          {result.summary && <div className={card}><p className="text-[13px] text-slate-300">{result.summary}</p></div>}
          <div className="space-y-2">
            {(result.findings || []).map((f, i) => (
              <div key={i} className={card}>
                <div className="flex items-center gap-2">
                  <span className={sevColor[f.severity] || 'text-slate-400'}>[{f.severity}]</span>
                  <span className="font-mono text-[11px] text-blue-300">{f.file}{f.line ? ':' + f.line : ''}</span>
                  <span className="text-[11px] text-slate-500">{f.category}</span>
                </div>
                <p className="text-[13px] text-slate-300 mt-1">{f.detail}</p>
                {f.recommendation && <p className="text-[12px] text-emerald-400/80 mt-1">→ {f.recommendation}</p>}
              </div>
            ))}
          </div>
          <p className="text-[11px] text-slate-600">{result.disclaimer}</p>
        </>
      )}
    </div>
  )
}

export function WorkflowPage({ section }) {
  const approvals = useEndpoint('/api/advanced/approvals')
  const recs = useEndpoint('/api/advanced/rollback-recommendations')
  const cov = useEndpoint('/api/advanced/coverage')
  const health = useEndpoint('/api/advanced/health')
  if (section === 'ai-review') return <AIReviewSection />
  if (section === 'approvals') {
    const p = approvals.data?.pending || []
    return <div className="space-y-3">
      {p.map(m => <div key={m.id} className={card}>
        <div className="flex items-center gap-2"><StatusBadge s="pending" /><span className="font-mono text-[12px] text-blue-300">{m.event_type}</span><span className="text-[11px] text-slate-500 ml-auto">{m.created_at?.slice(5, 16).replace('T', ' ')}</span></div>
        <p className="text-[13px] text-slate-300 mt-1">{m.description}</p>
        <p className="text-[11px] text-slate-500 mt-1">Awaiting commit/rollback decision — commits require explicit approval via API key.</p>
      </div>)}
      {!p.length && <div className={card}><EmptyState icon="✓" title="No pending approvals" hint="Modification commits awaiting your decision will appear here." /></div>}
      {approvals.data?.note && <p className="text-[11px] text-slate-600">{approvals.data.note}</p>}
    </div>
  }
  if (section === 'rollback-recs') {
    const r = recs.data?.recommendations || []
    return <div className="space-y-3">
      {r.map(x => <div key={x.id} className={card}>
        <div className="flex items-center gap-2"><StatusBadge s="failure" /><span className="font-mono text-[12px] text-blue-300">{x.event_type}</span></div>
        <p className="text-[13px] text-slate-300 mt-1">{x.description}</p>
        <p className="text-[12px] text-yellow-400/90 mt-1">→ {x.recommendation}</p>
        <p className="text-[10px] text-slate-600 mt-1">Manual confirmation required — never automatic.</p>
      </div>)}
      {!r.length && <div className={card}><EmptyState icon="↩" title="No rollback recommendations" hint="The system suggests rollbacks only after detected failures." /></div>}
    </div>
  }
  if (section === 'coverage') {
    return <div className={card}><p className="text-slate-300">{cov.data?.coverage_percentage}</p><p className="text-[11px] text-slate-600 mt-2">{cov.data?.note}</p></div>
  }
  // scorecard / health
  const h = health.data
  return <div className="space-y-4">
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
      <div className={card}><div className="text-3xl font-semibold text-white">{h?.score ?? '…'}</div><div className="text-xs text-slate-400 mt-1">Health score /100</div></div>
    </div>
    <div className={card}>
      <h3 className="text-sm font-medium text-white mb-2">Scoring formula</h3>
      {h?.formula && Object.entries(h.formula).map(([k, v]) => <div key={k} className="text-[13px] text-slate-300 py-1"><span className="text-slate-500 capitalize">{k.replace('_', ' ')}:</span> {v}</div>)}
      <p className="text-[11px] text-slate-600 mt-2">{h?.note}</p>
    </div>
    <div className={card}><p className="text-[12px] text-slate-500">Coverage: {cov.data?.coverage_percentage}</p></div>
  </div>
}

// ---------- Phase 7: Repo Explorer, Code Diff, Reports ----------
export function RepoExplorerPage() {
  const [repo, setRepo] = useState('https://github.com/pallets/click')
  const [go, setGo] = useState(repo)
  const [open, setOpen] = useState({})
  const { data, err, busy } = useEndpoint('/api/advanced/intelligence', { repo_url: go })
  const files = data?.files || []
  const tree = {}
  files.forEach(f => {
    const parts = f.path.split('/')
    let node = tree
    parts.forEach((p, i) => {
      node[p] = node[p] || { dirs: {}, file: i === parts.length - 1 ? f : null }
      node = node[p].dirs
    })
  })
  const renderNode = (name, node, depth) => {
    const isDir = Object.keys(node.dirs).length > 0
    const key = name + depth
    return (
      <div key={key}>
        <div className="flex items-center gap-1 py-0.5" style={{ paddingLeft: depth * 14 }}>
          {isDir && <button onClick={() => setOpen(o => ({ ...o, [key]: !o[key] }))} className="text-slate-500 w-4">{open[key] ? '▾' : '▸'}</button>}
          {!isDir && <span className="w-4" />}
          <span className={isDir ? 'text-slate-300' : 'text-blue-300 font-mono text-[12px]'}>{name}</span>
          {node.file && <span className="text-[10px] text-slate-600 ml-2">{node.file.lines}L · {node.file.function_count}fn</span>}
        </div>
        {isDir && open[key] && Object.entries(node.dirs).map(([n, c]) => renderNode(n, c, depth + 1))}
      </div>
    )
  }
  return (
    <div className="space-y-3">
      <div className={`${card} flex gap-2`}>
        <Input value={repo} onChange={e => setRepo(e.target.value)} placeholder="Repository URL" className="flex-1" />
        <Button size="sm" onClick={() => setGo(repo)}>Load</Button>
      </div>
      {busy && <div className={card}><Skeleton lines={5} /></div>}
      {err && <div className={card}><p className="text-red-400">{err}</p></div>}
      {data?.success && (
        <div className={card}>
          <p className="text-[11px] text-slate-500 mb-2">{data.scanned} Python files analyzed (AST) · {data.python_files} total · other languages not parsed</p>
          <div className="max-h-[480px] overflow-y-auto font-mono text-[12px]">
            {Object.entries(tree).map(([n, c]) => renderNode(n, c, 0))}
          </div>
        </div>
      )}
    </div>
  )
}

export function CodeDiffPage() {
  const [repo, setRepo] = useState('https://github.com/octocat/Spoon-Knife')
  const [req, setReq] = useState('Change the main heading text')
  const [files, setFiles] = useState('index.html')
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const run = async () => {
    setBusy(true); setErr(null); setResult(null)
    try {
      const r = await fetch('http://localhost:8000/repository/modify', {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-API-Key': sessionStorage.getItem('telebot_api_key') || '' },
        body: JSON.stringify({ repository_url: repo, change_request: req, target_files: files.split(',').map(f => f.trim()).filter(Boolean) })
      })
      const d = await r.json()
      if (!r.ok) setErr(d.detail || 'Modification failed')
      else setResult(d)
    } catch (e) { setErr(e.message) }
    setBusy(false)
  }
  return (
    <div className="space-y-4">
      <div className={card}>
        <div className="grid md:grid-cols-3 gap-2">
          <Input value={repo} onChange={e => setRepo(e.target.value)} placeholder="Repository URL" className="md:col-span-1" />
          <Input value={files} onChange={e => setFiles(e.target.value)} placeholder="Target files (comma-sep)" />
          <Input value={req} onChange={e => setReq(e.target.value)} placeholder="Change request" />
        </div>
        <Button onClick={run} disabled={busy} className="mt-2">
          {busy ? 'Generating…' : 'Generate Diff (requires API key in topbar)'}</Button>
        {err && <p className="text-red-400 text-sm mt-2">{err}</p>}
      </div>
      {result && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className={card}><div className="text-lg font-semibold text-white">{result.risk_level}</div><div className="text-xs text-slate-400">Risk</div></div>
            <div className={card}><div className="text-lg font-semibold text-white">{result.files_modified}</div><div className="text-xs text-slate-400">Files</div></div>
            <div className={card}><div className="text-sm font-medium text-blue-300 pt-1">{result.provider || '—'}</div><div className="text-xs text-slate-400">{result.model || ''}{result.fallback_used ? ' (fallback)' : ''}</div></div>
            <div className={card}><div className="text-sm text-slate-300 pt-1">{result.all_changes?.length ?? 0} changes</div><div className="text-xs text-slate-400">Snippets</div></div>
          </div>
          <div className={card}>
            <h3 className="text-sm font-medium text-white mb-2">Unified diff</h3>
            <pre className="text-[12px] font-mono bg-slate-950 rounded p-3 overflow-x-auto text-slate-300 whitespace-pre-wrap">{result.preview?.unified_diff || '(no diff)'}</pre>
          </div>
          {(result.all_changes || []).slice(0, 10).map((c, i) => (
            <div key={i} className={card}>
              <div className="font-mono text-[11px] text-blue-300">{c.file}:{c.line}</div>
              <div className="grid md:grid-cols-2 gap-2 mt-1 font-mono text-[12px]">
                <pre className="bg-red-950/40 rounded p-2 overflow-x-auto text-red-300">- {c.old}</pre>
                <pre className="bg-emerald-950/40 rounded p-2 overflow-x-auto text-emerald-300">+ {c.new}</pre>
              </div>
            </div>
          ))}
          <p className="text-[11px] text-slate-600">Preview only — committing requires explicit approval and API key via Commit History.</p>
        </>
      )}
    </div>
  )
}
export function ReportsPage() {
  const [days, setDays] = useState(30)
  const { data, err } = useEndpoint('/api/advanced/report', { days })
  const csvUrl = `http://localhost:8000/api/advanced/report.csv?days=${days}`
  if (busy) return <div className={card}><Skeleton lines={5} /></div>
  const maxDay = Math.max(1, ...(data?.by_day || []).map(d => d.count))
  return (
    <div className="space-y-4">
      <div className={`${card} flex items-center gap-3`}>
        <label className="text-sm text-slate-400">Range:</label>
        {[7, 30, 90].map(d => <button key={d} onClick={() => setDays(d)} className={`px-3 py-1 rounded text-sm ${days === d ? 'bg-blue-600 text-white' : 'bg-slate-800 text-slate-300'}`}>{d}d</button>)}
        <a href={csvUrl} className="ml-auto px-3 py-1 rounded bg-emerald-700 text-sm text-white">Download CSV</a>
      </div>
      {err && <div className={card}><p className="text-red-400">{err}</p></div>}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[['Total events', data?.total_events], ['Categories', data ? Object.keys(data.by_category || {}).length : '—'],
          ['Success', data?.by_status?.success], ['Failures', data?.by_status?.failure]].map(([l, v]) => (
          <div key={l} className={card}><div className="text-xl font-semibold text-white">{v ?? '…'}</div><div className="text-xs text-slate-400 mt-1">{l}</div></div>))}
      </div>
      <div className="grid md:grid-cols-2 gap-4">
        <div className={card}>
          <h3 className="text-sm font-medium text-white mb-3">Events per day</h3>
          <div className="flex items-end gap-1 h-32">
            {(data?.by_day || []).map(d => <div key={d.date} className="flex-1 bg-blue-500/60 rounded-t" style={{ height: `${d.count / maxDay * 100}%` }} title={`${d.date}: ${d.count}`} />)}
          </div>
        </div>
        <div className={card}>
          <h3 className="text-sm font-medium text-white mb-2">By category</h3>
          {Object.entries(data?.by_category || {}).map(([k, v]) => (
            <div key={k} className="flex justify-between text-[13px] py-1"><span className="text-slate-300">{k}</span><span className="text-blue-300 font-mono">{v}</span></div>))}
          {!data?.by_category && <EmptyState icon="▤" title="No report data" hint="Activity in the selected range will appear here." />}
        </div>
      </div>
    </div>
  )
}
