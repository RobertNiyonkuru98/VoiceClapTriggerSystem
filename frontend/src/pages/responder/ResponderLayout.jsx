import { Outlet, NavLink, useNavigate } from 'react-router-dom';
import { Activity, History, User, LogOut } from 'lucide-react';
import axios from 'axios';
import './cad.css';

function SideLink({ to, end, icon: Icon, children }) {
  return (
    <NavLink to={to} end={end} className={({ isActive }) => `cad-link${isActive ? ' active' : ''}`}>
      <Icon size={18} aria-hidden="true" /> {children}
    </NavLink>
  );
}

export default function ResponderLayout({ user, setUser }) {
  const navigate = useNavigate();

  const handleLogout = () => {
    localStorage.removeItem('token');
    delete axios.defaults.headers.common['Authorization'];
    setUser(null);
    navigate('/login');
  };

  const roleLabels = {
    health_responder: 'Medical Unit',
    fire_responder: 'Fire Unit',
    police_responder: 'Police Unit'
  };

  return (
    <div className="app-layout cad">
      <header className="sidebar">
        <div className="cad-brand">
          <div className="brand-font">MTEAS</div>
          <div className="unit">{roleLabels[user.role] || 'Responder'}</div>
          <div className="muted">{user.username}</div>
        </div>

        <nav className="cad-nav" aria-label="Responder">
          <SideLink to="/responder" end icon={Activity}>Live feed</SideLink>
          <SideLink to="/responder/history" icon={History}>History</SideLink>
          <SideLink to="/responder/profile" icon={User}>Profile</SideLink>
          <button type="button" onClick={handleLogout} className="cad-link logout">
            <LogOut size={18} aria-hidden="true" /> Log out
          </button>
          <div className="cad-credit">Created by Tony Robert · 2026</div>
        </nav>
      </header>

      <div className="main-content">
        <main className="page-container">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
