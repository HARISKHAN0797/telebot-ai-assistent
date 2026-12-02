import React, { useState, useEffect, createContext, useContext, useCallback } from 'react'

// Shared UI primitives - Tailwind-only, no external deps.

export function Card({ className = '', children, ...rest }) {
  return (
    <div className={`rounded-xl border border-slate-800/70 bg-[#10151f] shadow-sm ${className}`} {...rest}>
      {children}
    </div>
  )
}

export function Badge({ tone = 'slate', className = '', children }) {
  const tones = {
    slate: 'bg-slate-800/70 text-slate-300 border-slate-700/60',
    blue: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
    violet: 'bg-violet-500/15 text-violet-300 border-violet-500/30',
    cyan: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
    green: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    red: 'bg-red-500/15 text-red-300 border-red-500/30',
    amber: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  }
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-md text-xs font-medium border ${tones[tone] || tones.slate} ${className}`}>
      {children}
    </span>
  )
}

export function Button({ variant = 'primary', size = 'md', className = '', children, ...rest }) {
  const variants = {
    primary: 'bg-blue-600 hover:bg-blue-500 text-white',
    violet: 'bg-violet-600 hover:bg-violet-500 text-white',
    ghost: 'bg-transparent hover:bg-slate-800/70 text-slate-300 border border-slate-700/60',
    danger: 'bg-red-600/90 hover:bg-red-500 text-white',
  }
  const sizes = { sm: 'px-2.5 py-1 text-xs', md: 'px-4 py-2 text-sm', lg: 'px-5 py-2.5 text-sm' }
  return (
    <button className={`inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition disabled:opacity-50 disabled:cursor-not-allowed ${variants[variant]} ${sizes[size]} ${className}`} {...rest}>
      {children}
    </button>
  )
}

export function Spinner({ className = '' }) {
  return (
    <svg className={`animate-spin ${className}`} width="18" height="18" viewBox="0 0 24 24" fill="none">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-90" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
    </svg>
  )
}

export function EmptyState({ icon = '◇', title, hint, action }) {
  return (
    <div className="flex flex-col items-center justify-center py-12 text-center">
      <div className="text-3xl text-slate-600 mb-3">{icon}</div>
      <p className="text-slate-300 font-medium">{title}</p>
      {hint && <p className="text-sm text-slate-500 mt-1 max-w-sm">{hint}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

class ErrorBoundaryInner extends React.Component {
  constructor(props) { super(props); this.state = { error: null } }
  static getDerivedStateFromError(error) { return { error } }
  componentDidCatch(error, info) { console.error('UI error:', error, info?.componentStack) }
  render() {
    if (this.state.error) {
      return (
        <div className="m-6 rounded-xl border border-red-500/30 bg-red-500/10 p-6 text-center">
          <p className="text-red-300 font-semibold">Something went wrong</p>
          <p className="text-sm text-red-200/70 mt-1 break-all">{String(this.state.error).slice(0, 300)}</p>
          <button className="mt-4 px-3 py-1.5 rounded-lg border border-slate-600 text-sm text-slate-300 hover:bg-slate-800" onClick={() => this.setState({ error: null })}>Dismiss</button>
        </div>
      )
    }
    return this.props.children
  }
}
export function ErrorBoundary({ children }) { return <ErrorBoundaryInner>{children}</ErrorBoundaryInner> }

// --- Toast system ---
const ToastContext = createContext({ push: () => {} })
export function useToast() { return useContext(ToastContext) }

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const push = useCallback((msg, tone = 'info') => {
    const id = Date.now() + Math.random()
    setToasts(t => [...t, { id, msg, tone }])
    setTimeout(() => setToasts(t => t.filter(x => x.id !== id)), 4000)
  }, [])
  const tones = { info: 'border-blue-500/40 text-blue-200', success: 'border-emerald-500/40 text-emerald-200', error: 'border-red-500/40 text-red-200' }
  return (
    <ToastContext.Provider value={{ push }}>
      {children}
      <div className="fixed bottom-4 right-4 z-[100] space-y-2 max-w-sm">
        {toasts.map(t => (
          <div key={t.id} className={`rounded-lg border bg-[#10151f]/95 px-4 py-2.5 text-sm shadow-lg backdrop-blur ${tones[t.tone] || tones.info}`}>
            {t.msg}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

// --- Confirm dialog ---
export function ConfirmDialog({ open, title, body, confirmLabel = 'Confirm', danger = false, onConfirm, onCancel }) {
  useEffect(() => {
    if (!open) return
    const onKey = (e) => { if (e.key === 'Escape') onCancel?.() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onCancel])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-[90] flex items-center justify-center bg-black/60 px-4" onClick={onCancel} role="dialog" aria-modal="true">
      <div className="w-full max-w-sm rounded-xl border border-slate-700 bg-[#10151f] p-5 shadow-2xl" onClick={e => e.stopPropagation()}>
        <h3 className="font-semibold text-slate-100">{title}</h3>
        {body && <p className="text-sm text-slate-400 mt-2">{body}</p>}
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" size="sm" onClick={onCancel}>Cancel</Button>
          <Button variant={danger ? 'danger' : 'primary'} size="sm" onClick={onConfirm}>{confirmLabel}</Button>
        </div>
      </div>
    </div>
  )
}

// --- Form & data primitives (Stage 7a) ---
const inputCls = 'w-full bg-slate-900/60 border border-slate-700/60 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500 outline-none focus:border-blue-500 transition disabled:opacity-50 disabled:cursor-not-allowed'

export function Input({ label, className = '', id, ...rest }) {
  const input = <input id={id} className={`${inputCls} ${className}`} {...rest} />
  if (!label) return input
  return (
    <label className="block">
      <span className="block text-xs font-medium text-slate-400 mb-1.5">{label}</span>
      {input}
    </label>
  )
}

export function Textarea({ label, className = '', id, ...rest }) {
  const ta = <textarea id={id} className={`${inputCls} resize-none ${className}`} {...rest} />
  if (!label) return ta
  return (
    <label className="block">
      <span className="block text-xs font-medium text-slate-400 mb-1.5">{label}</span>
      {ta}
    </label>
  )
}

export function Select({ label, className = '', id, children, ...rest }) {
  const sel = <select id={id} className={`${inputCls} ${className}`} {...rest}>{children}</select>
  if (!label) return sel
  return (
    <label className="block">
      <span className="block text-xs font-medium text-slate-400 mb-1.5">{label}</span>
      {sel}
    </label>
  )
}

export function Table({ head, children, className = '' }) {
  return (
    <div className={`overflow-x-auto rounded-xl border border-slate-800/70 ${className}`}>
      <table className="w-full text-sm">
        <thead>
          <tr className="bg-slate-800/40 text-left">
            {head.map((h, i) => <th key={i} className="px-3 py-2 text-[11px] uppercase tracking-wide text-slate-500 font-medium whitespace-nowrap">{h}</th>)}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800/50">{children}</tbody>
      </table>
    </div>
  )
}

export function Td({ className = '', children, ...rest }) {
  return <td className={`px-3 py-2 text-[13px] text-slate-300 align-top ${className}`} {...rest}>{children}</td>
}

export function Skeleton({ className = '', lines = 3 }) {
  return (
    <div className={`space-y-2 ${className}`} aria-hidden="true">
      {Array.from({ length: lines }).map((_, i) => (
        <div key={i} className="h-4 rounded bg-slate-800/60 animate-pulse" style={{ width: `${100 - i * 12}%` }} />
      ))}
    </div>
  )
}

export function Tooltip({ text, children }) {
  const [show, setShow] = useState(false)
  return (
    <span className="relative inline-flex" onMouseEnter={() => setShow(true)} onMouseLeave={() => setShow(false)}
      onFocus={() => setShow(true)} onBlur={() => setShow(false)}>
      {children}
      {show && text && (
        <span role="tooltip" className="absolute bottom-full left-1/2 -translate-x-1/2 mb-1.5 z-50 whitespace-nowrap rounded-md bg-[#0d1526] border border-slate-700 px-2 py-1 text-[11px] text-slate-200 shadow-lg pointer-events-none">
          {text}
        </span>
      )}
    </span>
  )
}
