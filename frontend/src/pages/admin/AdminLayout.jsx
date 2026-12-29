import { Outlet, NavLink, useNavigate } from 'react-router-dom';
import { LayoutDashboard, List, Home, Settings, LogOut, Terminal, Radio, Users } from 'lucide-react';
import axios from 'axios';

function SideNavLink({ to, end, icon: Icon, children }) {
  return (
    <NavLink to={to} end={end} className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}>
      <Icon size={20} aria-hidden="true" /> {children}
    </NavLink>
  );
}

export default function AdminLayout({ user, setUser }) {
  const navigate = useNavigate();

  const handleLogout = () => {
    localStorage.removeItem('token');
    delete axios.defaults.headers.common['Authorization'];
    setUser(null);
    navigate('/login');
  };

  return (
    <div className="app-layout">
      {/* Sidebar */}
      <aside className="sidebar on-ink">
        <div className="sidebar-brand">
          <div className="brand">MTEAS</div>
          <div>Admin Console</div>
        </div>

        <nav aria-label="Admin">
          <div className="nav-group">Main</div>
          <SideNavLink to="/admin" end icon={LayoutDashboard}>Overview</SideNavLink>
          <SideNavLink to="/admin/live" icon={Radio}>Live now</SideNavLink>
          <SideNavLink to="/admin/logs" icon={List}>Alert Logs</SideNavLink>
          <SideNavLink to="/admin/households" icon={Home}>Households</SideNavLink>
          <SideNavLink to="/admin/community" icon={Users}>Community</SideNavLink>

          <div className="nav-group">System</div>
          <SideNavLink to="/admin/system-logs" icon={Terminal}>System Logs</SideNavLink>
          <SideNavLink to="/admin/settings" icon={Settings}>Settings</SideNavLink>

          <div className="sidebar-end">
            <button type="button" onClick={handleLogout} className="nav-link">
              <LogOut size={20} aria-hidden="true" /> Logout
            </button>
            <div className="credit">Created by Tony Robert · 2026</div>
          </div>
        </nav>
      </aside>

      {/* Main Content Area */}
      <div className="main-content">
        <header className="topbar">
          <div className="system-name">Multi-Trigger Emergency Assistance System</div>
          <div className="row">
            <span>Signed in as <strong>{user.username}</strong></span>
            <span className="avatar" aria-hidden="true">{user.username.charAt(0).toUpperCase()}</span>
          </div>
        </header>

        <main className="page-container">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
