import { Outlet, NavLink, useNavigate } from 'react-router-dom';
import { Activity, History, User, LogOut } from 'lucide-react';
import axios from 'axios';
import ServiceSign from '../../components/ServiceSign';
import './cad.css';

function TopLink({ to, end, icon: Icon, children }) {
  return (
    <NavLink to={to} end={end} className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}>
      <Icon size={20} aria-hidden="true" /> {children}
    </NavLink>
  );
}

const UNITS = {
  health_responder: 'Health Unit',
  fire_responder: 'Fire Unit',
  police_responder: 'Police Unit',
};

export default function ResponderLayout({ user, setUser }) {
  const navigate = useNavigate();

  const handleLogout = () => {
    localStorage.removeItem('token');
    delete axios.defaults.headers.common['Authorization'];
    setUser(null);
    navigate('/login');
  };

  return (
    <div className="cad">
      <header className="cad-top on-ink">
        <div className="cad-brand">
          <ServiceSign category={user.role.split('_')[0]} />
          <span className="brand">MTEAS</span>
          <span className="unit">{UNITS[user.role] || 'Responder'}</span>
          <span>{user.username}</span>
        </div>

        <nav className="cad-nav" aria-label="Responder">
          <TopLink to="/responder" end icon={Activity}>Live feed</TopLink>
          <TopLink to="/responder/history" icon={History}>History</TopLink>
          <TopLink to="/responder/profile" icon={User}>Profile</TopLink>
          <button type="button" onClick={handleLogout} className="nav-link">
            <LogOut size={20} aria-hidden="true" /> Log out
          </button>
        </nav>
      </header>

      <main className="cad-main">
        <Outlet />
      </main>
      <footer className="credit">Created by Tony Robert · 2026</footer>
    </div>
  );
}
