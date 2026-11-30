import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider, useAuth } from '@/context/AuthContext';
import { Layout } from '@/components/Layout';
import { LoginPage } from '@/pages/LoginPage';
import { CitizenPortal } from '@/pages/CitizenPortal';
import { ResponderPortal } from '@/pages/ResponderPortal';
import { AdminDashboard } from '@/pages/AdminDashboard';
import { MapPage } from '@/pages/MapPage';
import { EvaluationPage } from '@/pages/EvaluationPage';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 10_000,
    },
  },
});

function ProtectedRoute({
  children,
  roles,
}: {
  children: React.ReactNode;
  roles?: ('citizen' | 'responder' | 'admin')[];
}) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-slate-600 text-sm">
        Verifying session...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) {
    if (user.role === 'admin') return <Navigate to="/admin" replace />;
    if (user.role === 'responder') return <Navigate to="/responder" replace />;
    return <Navigate to="/citizen" replace />;
  }
  return <Layout>{children}</Layout>;
}

function HomeRedirect() {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  if (user.role === 'admin') return <Navigate to="/admin" replace />;
  if (user.role === 'responder') return <Navigate to="/responder" replace />;
  return <Navigate to="/citizen" replace />;
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/" element={<HomeRedirect />} />

            {/* Citizen */}
            <Route
              path="/citizen"
              element={
                <ProtectedRoute roles={['citizen', 'admin']}>
                  <CitizenPortal tab="report" />
                </ProtectedRoute>
              }
            />
            <Route
              path="/citizen/reports"
              element={
                <ProtectedRoute roles={['citizen', 'admin']}>
                  <CitizenPortal tab="reports" />
                </ProtectedRoute>
              }
            />
            <Route
              path="/citizen/help"
              element={
                <ProtectedRoute>
                  <CitizenPortal tab="help" />
                </ProtectedRoute>
              }
            />

            {/* Responder */}
            <Route
              path="/responder"
              element={
                <ProtectedRoute roles={['responder', 'admin']}>
                  <ResponderPortal />
                </ProtectedRoute>
              }
            />

            {/* Admin */}
            <Route
              path="/admin"
              element={
                <ProtectedRoute roles={['admin']}>
                  <AdminDashboard section="overview" />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin/incidents"
              element={
                <ProtectedRoute roles={['admin']}>
                  <AdminDashboard section="incidents" />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin/resources"
              element={
                <ProtectedRoute roles={['admin']}>
                  <AdminDashboard section="resources" />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin/allocation"
              element={
                <ProtectedRoute roles={['admin']}>
                  <AdminDashboard section="allocation" />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin/facilities"
              element={
                <ProtectedRoute roles={['admin']}>
                  <AdminDashboard section="facilities" />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin/duplicates"
              element={
                <ProtectedRoute roles={['admin']}>
                  <AdminDashboard section="duplicates" />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin/feeds"
              element={
                <ProtectedRoute roles={['admin']}>
                  <AdminDashboard section="feeds" />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin/audit"
              element={
                <ProtectedRoute roles={['admin']}>
                  <AdminDashboard section="audit" />
                </ProtectedRoute>
              }
            />

            {/* Shared Map & Authorized Evaluation */}
            <Route
              path="/map"
              element={
                <ProtectedRoute>
                  <MapPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/evaluation"
              element={
                <ProtectedRoute roles={['admin', 'responder']}>
                  <EvaluationPage />
                </ProtectedRoute>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
