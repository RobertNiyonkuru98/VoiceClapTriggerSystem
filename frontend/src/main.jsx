import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import AlertLink from './pages/AlertLink.jsx'
import ToastProvider from './components/ToastProvider.jsx'
import '../../design/tokens.css'
import './index.css'
import 'leaflet/dist/leaflet.css';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ToastProvider>
      {/* the private link page needs no sign-in and must never send one */}
      {window.location.pathname === '/a' ? <AlertLink /> : <App />}
    </ToastProvider>
  </React.StrictMode>,
)
