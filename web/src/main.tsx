import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { registerSW } from 'virtual:pwa-register'
import './index.css'
import App from './App.tsx'
import { AccountGate } from './Accounts'
import { PlaylistProvider } from './Playlists'

registerSW({ immediate: true })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <AccountGate><PlaylistProvider><App /></PlaylistProvider></AccountGate>
    </BrowserRouter>
  </StrictMode>,
)
