import { createContext, useContext, useState, useCallback, useEffect } from 'react'

// TELEBOT design tokens - dark-first developer dashboard palette.
// Charcoal/navy surfaces with blue/violet/cyan accents.
export const tokens = {
  dark: {
    bg: '#0b0f17', surface: '#10151f', surface2: '#151b28', border: '#1e2637',
    accent: '#3b82f6', accent2: '#8b5cf6', accent3: '#22d3ee',
    text: '#e2e8f0', textDim: '#94a3b8', textMuted: '#64748b',
  },
  light: {
    bg: '#f6f8fb', surface: '#ffffff', surface2: '#eef1f7', border: '#dbe2ee',
    accent: '#2563eb', accent2: '#7c3aed', accent3: '#0891b2',
    text: '#0f172a', textDim: '#475569', textMuted: '#94a3b8',
  },
}

const ThemeContext = createContext({ theme: 'dark', toggle: () => {} })

export function ThemeProvider({ children }) {
  const [theme, setTheme] = useState(() => localStorage.getItem('telebot_theme') || 'dark')
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('telebot_theme', theme)
  }, [theme])
  const toggle = useCallback(() => setTheme(t => (t === 'dark' ? 'light' : 'dark')), [])
  return <ThemeContext.Provider value={{ theme, toggle }}>{children}</ThemeContext.Provider>
}

export function useTheme() { return useContext(ThemeContext) }
