import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import { DemoProvider } from './platform/demo.jsx'
import { ThemeProvider } from './theme.jsx'
import { ToastProvider, ErrorBoundary } from './components/ui.jsx'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <DemoProvider>
      <ThemeProvider>
        <ToastProvider>
          <ErrorBoundary><App /></ErrorBoundary>
        </ToastProvider>
      </ThemeProvider>
    </DemoProvider>
  </React.StrictMode>,
)
