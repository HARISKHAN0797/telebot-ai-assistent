import { createContext, useContext, useState, useCallback } from 'react'

const DemoContext = createContext({ demo: false, setDemo: () => {} })

export function DemoProvider({ children }) {
  const [demo, setDemoState] = useState(() => localStorage.getItem('telebot_demo_mode') === '1')
  const setDemo = useCallback((v) => {
    setDemoState(v)
    localStorage.setItem('telebot_demo_mode', v ? '1' : '0')
  }, [])
  return <DemoContext.Provider value={{ demo, setDemo }}>{children}</DemoContext.Provider>
}

export function useDemo() {
  return useContext(DemoContext)
}
