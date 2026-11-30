import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  Bell,
  Building2,
  ClipboardList,
  Compass,
  FileCheck2,
  Globe,
  LayoutDashboard,
  LogOut,
  MapPin,
  Package,
  Radio,
  ShieldAlert,
  Sliders,
  Users,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { apiFetch } from '@/lib/api';
import { t } from '@/i18n/translations';

interface NotificationItem {
  id: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export function Layout({ children }: { children: React.ReactNode }) {
  const { user, language, setLanguage, dataOrigin, setDataOrigin, logout } = useAuth();
  const location = useLocation();
  const [showNotifs, setShowNotifs] = React.useState(false);

  const { data: notifications = [], refetch: refetchNotifs } = useQuery({
    queryKey: ['notifications'],
    queryFn: () => apiFetch<NotificationItem[]>('/notifications'),
    enabled: !!user,
    refetchInterval: 20000,
  });

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const markAllRead = async () => {
    await apiFetch('/notifications/read-all', { method: 'POST' });
    void refetchNotifs();
  };

  if (!user) return <>{children}</>;

  const citizenNav = [
    { to: '/citizen', label: t(language, 'reportEmergency'), icon: AlertTriangle },
    { to: '/citizen/reports', label: t(language, 'myReports'), icon: ClipboardList },
    { to: '/citizen/help', label: t(language, 'findNearbyHelp'), icon: Compass },
    { to: '/map', label: t(language, 'emergencyMap'), icon: MapPin },
  ];

  const responderNav = [
    { to: '/responder', label: t(language, 'assignedEmergencies'), icon: ShieldAlert },
    { to: '/map', label: t(language, 'locationDirections'), icon: MapPin },
    { to: '/citizen/help', label: t(language, 'hospitalsShelters'), icon: Building2 },
    { to: '/evaluation', label: t(language, 'projectEvaluation'), icon: Sliders },
  ];

  const adminNav = [
    { to: '/admin', label: t(language, 'overview'), icon: LayoutDashboard },
    { to: '/admin/incidents', label: t(language, 'incidents'), icon: FileCheck2 },
    { to: '/map', label: t(language, 'emergencyMap'), icon: MapPin },
    { to: '/admin/resources', label: t(language, 'resourceInventory'), icon: Package },
    { to: '/admin/allocation', label: t(language, 'resourceAllocation'), icon: Sliders },
    { to: '/admin/facilities', label: t(language, 'hospitalsShelters'), icon: Building2 },
    { to: '/admin/duplicates', label: t(language, 'duplicates'), icon: Users },
    { to: '/admin/feeds', label: t(language, 'externalFeeds'), icon: Radio },
    { to: '/admin/audit', label: t(language, 'auditLogs'), icon: ClipboardList },
    { to: '/evaluation', label: t(language, 'projectEvaluation'), icon: Compass },
  ];

  const navItems =
    user.role === 'admin' ? adminNav : user.role === 'responder' ? responderNav : citizenNav;

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      {(user.is_demo || dataOrigin === 'demo') && (
        <div
          role="status"
          className="bg-amber-500 text-slate-950 px-4 py-2 text-sm font-semibold flex items-center justify-center gap-2 text-center"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{t(language, 'demoBanner')}</span>
        </div>
      )}

      <header className="bg-slate-900 text-white border-b border-slate-800 sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <Link to="/" className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-lg bg-blue-600 flex items-center justify-center font-bold text-white shadow">
              DM
            </div>
            <div>
              <div className="font-bold text-lg leading-tight">{t(language, 'appName')}</div>
              <div className="text-xs text-slate-300">{t(language, 'tagline')}</div>
            </div>
          </Link>

          <div className="flex items-center gap-3 flex-wrap">
            {user.role !== 'citizen' && (
              <div className="flex items-center bg-slate-800 rounded-lg p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setDataOrigin('demo')}
                  className={`px-2.5 py-1 rounded-md font-medium transition ${
                    dataOrigin === 'demo' ? 'bg-amber-400 text-slate-950' : 'text-slate-300 hover:text-white'
                  }`}
                >
                  DEMO DATA
                </button>
                <button
                  type="button"
                  onClick={() => setDataOrigin('live')}
                  className={`px-2.5 py-1 rounded-md font-medium transition ${
                    dataOrigin === 'live' ? 'bg-emerald-500 text-slate-950' : 'text-slate-300 hover:text-white'
                  }`}
                >
                  LIVE DATA
                </button>
              </div>
            )}

            <button
              type="button"
              onClick={() => setLanguage(language === 'en' ? 'te' : 'en')}
              aria-label="Toggle language"
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium"
            >
              <Globe className="h-3.5 w-3.5" />
              <span>{language === 'en' ? 'తెలుగు (TE)' : 'English (EN)'}</span>
            </button>

            <div className="relative">
              <button
                type="button"
                onClick={() => setShowNotifs((v) => !v)}
                aria-label="Notifications"
                className="relative p-2 rounded-lg bg-slate-800 hover:bg-slate-700"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -top-1 -right-1 h-4 min-w-[1rem] px-1 rounded-full bg-red-600 text-[10px] font-bold flex items-center justify-center">
                    {unreadCount}
                  </span>
                )}
              </button>

              {showNotifs && (
                <div className="absolute right-0 mt-2 w-80 bg-white text-slate-900 rounded-xl shadow-xl border border-slate-200 z-50 overflow-hidden">
                  <div className="px-4 py-2.5 bg-slate-100 flex items-center justify-between border-b">
                    <span className="font-semibold text-sm">Notifications</span>
                    <button
                      type="button"
                      onClick={markAllRead}
                      className="text-xs text-blue-700 hover:underline font-medium"
                    >
                      Mark all read
                    </button>
                  </div>
                  <div className="max-h-72 overflow-y-auto divide-y">
                    {notifications.length === 0 ? (
                      <div className="p-4 text-sm text-slate-500">No notifications yet.</div>
                    ) : (
                      notifications.slice(0, 10).map((n) => (
                        <div key={n.id} className={`p-3 text-sm ${n.is_read ? 'bg-white' : 'bg-blue-50'}`}>
                          <div className="font-semibold text-slate-900">{n.title}</div>
                          <div className="text-slate-600 text-xs mt-0.5">{n.message}</div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <div className="text-right hidden sm:block">
              <div className="text-sm font-medium">{user.full_name}</div>
              <div className="text-xs text-slate-300 uppercase tracking-wide">
                {user.role} {user.is_demo ? '• DEMO' : ''}
              </div>
            </div>

            <button
              type="button"
              onClick={() => void logout()}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-red-700 text-xs font-semibold transition"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>{t(language, 'logout')}</span>
            </button>
          </div>
        </div>
      </header>

      <div className="flex-1 max-w-7xl w-full mx-auto px-4 py-6 flex flex-col lg:flex-row gap-6">
        <aside className="lg:w-60 shrink-0">
          <nav aria-label="Primary Navigation" className="bg-white rounded-xl border border-slate-200 p-2 space-y-1 shadow-sm">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = location.pathname === item.to;
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className={`flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                    active
                      ? 'bg-blue-700 text-white shadow-sm'
                      : 'text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </aside>

        <main className="flex-1 min-w-0">{children}</main>
      </div>
    </div>
  );
}
