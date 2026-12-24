import React from 'react'
import ReactDOM from 'react-dom/client'
import '@fontsource/ibm-plex-sans/latin-400.css'
import '@fontsource/ibm-plex-sans/latin-600.css'
import { App } from './App'
import './styles/globals.css'
import { applySettings } from './utils/settings'

applySettings()

// A page restored by the Back button from the browser's cache could still show a
// handoff that is now locked by a check: load it afresh.
window.addEventListener('pageshow', (event) => {
  if (event.persisted) window.location.reload()
})

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
