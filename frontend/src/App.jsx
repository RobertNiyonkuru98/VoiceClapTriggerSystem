import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { useState, useEffect } from 'react';
import axios from 'axios';

import Login from './pages/Login';
import Signup from './pages/Signup';
import HouseholdSignup from './pages/HouseholdSignup';

// Admin Imports
import AdminLayout from './pages/admin/AdminLayout';
import Overview from './pages/admin/Overview';
import AlertLogs from './pages/admin/AlertLogs';
import Households from './pages/admin/Households';
import Settings from './pages/admin/Settings';
import SystemLogs from './pages/admin/SystemLogs';
import LiveNow from './pages/admin/LiveNow';
import Community from './pages/admin/Community';
import CommunitySignup from './pages/CommunitySignup';

// Responder Imports
import ResponderLayout from './pages/responder/ResponderLayout';
import LiveFeed from './pages/responder/LiveFeed';
import IncidentHistory from './pages/responder/IncidentHistory';
import ResponderProfile from './pages/responder/ResponderProfile';

// Configure Axios — VITE_API_URL is set per-environment (.env / Vercel dashboard)
axios.defaults.baseURL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export default function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const [unreachable, setUnreachable] = useState(false);

  useEffect(() => {
    const token = localStorage.getItem('token');
    if (!token) {
      setLoading(false);
      return undefined;
    }
    axios.defaults.headers.common['Authorization'] = `Bearer ${token}`;
    let timer = null;
    let left = false;
    const check = () => axios.get('/api/auth/me')
      .then(res => { if (!left) { setUser(res.data); setLoading(false); } })
      .catch(err => {
        if (left) return;
        // Only the server may end a session. A lost connection keeps it and tries again,
        // so a desk reloaded during an outage comes back by itself and rings.
        if ([401, 403].includes(err.response?.status)) {
          localStorage.removeItem('token');
          delete axios.defaults.headers.common['Authorization'];
          setLoading(false);
          return;
        }
        setUnreachable(true);
        timer = setTimeout(check, 3000);
      });
    check();
    return () => { left = true; clearTimeout(timer); };
  }, []);

  if (loading) {
    return (
      <div className="auth" role="status">
        {unreachable ? 'Cannot reach the server. Trying again…' : 'Loading Security Context...'}
      </div>
    );
  }

  // Role-based route guard
  const ProtectedRoute = ({ children, allowedRoles }) => {
    if (!user) return <Navigate to="/login" replace />;
    if (allowedRoles && !allowedRoles.includes(user.role)) {
      return <Navigate to="/" replace />;
    }
    return children;
  };

  const getDashboardRoute = () => {
    if (!user) return '/login';
    if (user.role === 'admin') return '/admin';
    return '/responder';
  };

  return (
    <BrowserRouter>
      <Routes>
        {/* Public Routes */}
        <Route path="/" element={<Navigate to={getDashboardRoute()} replace />} />
        <Route path="/login" element={user ? <Navigate to={getDashboardRoute()} replace /> : <Login setUser={setUser} />} />
        <Route path="/signup" element={<Signup />} />
        <Route path="/signup/household" element={<HouseholdSignup />} />
        <Route path="/signup/community" element={<CommunitySignup />} />

        {/* Administrator Portal */}
        <Route 
          path="/admin" 
          element={
            <ProtectedRoute allowedRoles={['admin']}>
              <AdminLayout user={user} setUser={setUser} />
            </ProtectedRoute>
          }
        >
          <Route index element={<Overview />} />
          <Route path="live" element={<LiveNow setUser={setUser} />} />
          <Route path="logs" element={<AlertLogs />} />
          <Route path="households" element={<Households />} />
          <Route path="community" element={<Community />} />
          <Route path="settings" element={<Settings />} />
          <Route path="system-logs" element={<SystemLogs />} />
        </Route>

        {/* Responder Portal */}
        <Route 
          path="/responder" 
          element={
            <ProtectedRoute allowedRoles={['health_responder', 'fire_responder', 'police_responder']}>
              <ResponderLayout user={user} setUser={setUser} />
            </ProtectedRoute>
          }
        >
          <Route index element={<LiveFeed user={user} setUser={setUser} />} />
          <Route path="history" element={<IncidentHistory user={user} />} />
          <Route path="profile" element={<ResponderProfile user={user} />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
