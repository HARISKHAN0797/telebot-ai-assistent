import { useState, useEffect } from 'react'
import { api } from '../services/api'
import { Card, Badge, Button, EmptyState, Input } from '../components/ui.jsx'
import { useTheme } from '../theme.jsx'

export default function SettingsPage() {
  const { theme, toggle } = useTheme()
  const [gh, setGh] = useState(null)
  const [apiKey, setApiKey] = useState(sessionStorage.getItem('telebot_api_key') || '')
  const [notice, setNotice] = useState('')

  useEffect(() => { api.getGitHubAuthStatus().then(setGh).catch(() => setGh({ connected: false })) }, [])

  const saveKey = () => {
    if (apiKey) sessionStorage.setItem('telebot_api_key', apiKey)
    else sessionStorage.removeItem('telebot_api_key')
    setNotice('API key saved for this session.')
  }

  const Section = ({ title, children }) => (
    <Card className="p-5"><h3 className="text-sm font-semibold text-white mb-3 uppercase tracking-wide text-slate-400">{title}</h3>{children}</Card>
  )

  return (
    <div className="space-y-5 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight">Settings</h1>
        <p className="text-sm text-slate-400 mt-1">Preferences and integrations — only real, functional controls</p>
      </div>
      {notice && <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-sm text-emerald-300">{notice}</div>}

      <Section title="Appearance">
        <div className="flex items-center justify-between">
          <div><p className="text-sm text-slate-200">Theme</p><p className="text-xs text-slate-500">Current: {theme}</p></div>
          <Button variant="ghost" size="sm" onClick={toggle}>{theme === 'dark' ? 'Switch to light' : 'Switch to dark'}</Button>
        </div>
      </Section>

      <Section title="GitHub">
        {gh?.connected ? (
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2"><Badge tone="green">connected</Badge><span className="text-sm text-slate-200">@{gh.github_login}</span></div>
            <Button variant="ghost" size="sm" onClick={async () => { await api.disconnectGitHub(); setGh({ connected: false }); setNotice('GitHub disconnected.') }}>Disconnect</Button>
          </div>
        ) : (
          <div className="flex items-center justify-between">
            <p className="text-sm text-slate-400">No GitHub account connected</p>
            <Badge tone="slate">not connected</Badge>
          </div>
        )}
        <p className="text-xs text-slate-500 mt-3">Reconnect via the Connect GitHub button on Repository Analysis.</p>
      </Section>

      <Section title="API Key">
        <p className="text-xs text-slate-500 mb-2">Required for protected operations (commit, rollback, AI modify). Stored in sessionStorage only — never sent anywhere except your backend.</p>
        <div className="flex gap-2 items-end">
          <div className="flex-1"><Input type="password" value={apiKey} onChange={e => setApiKey(e.target.value)} placeholder="TELEBOT_API_KEY" /></div>
          <Button size="sm" onClick={saveKey}>Save</Button>
        </div>
      </Section>

      <Section title="Telegram">
        <p className="text-sm text-slate-400">Bot integration is managed via webhook. Check the Telegram page for live status.</p>
      </Section>

      <Section title="AI Configuration">
        <p className="text-sm text-slate-400">AI provider: OpenRouter (configured server-side via OPENROUTER_API_KEY). No keys are stored in the frontend.</p>
      </Section>
    </div>
  )
}
