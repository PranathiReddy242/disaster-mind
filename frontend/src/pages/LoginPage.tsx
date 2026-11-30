import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertTriangle, Globe, Lock, ShieldCheck, UserPlus } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { apiFetch } from '@/lib/api';
import { t } from '@/i18n/translations';

export function LoginPage() {
  const { login, register, language, setLanguage } = useAuth();
  const navigate = useNavigate();

  const [mode, setMode] = useState<'login' | 'register' | 'reset'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [phone, setPhone] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [resetStep, setResetStep] = useState<'request' | 'confirm'>('request');
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const routeForRole = (role: string) => {
    if (role === 'admin') return '/admin';
    if (role === 'responder') return '/responder';
    return '/citizen';
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setSubmitting(true);
    try {
      if (mode === 'login') {
        const user = await login(email, password);
        navigate(routeForRole(user.role));
      } else if (mode === 'register') {
        const user = await register({
          email,
          password,
          full_name: fullName,
          phone: phone || undefined,
          preferred_language: language,
        });
        navigate(routeForRole(user.role));
      } else if (mode === 'reset') {
        if (resetStep === 'request') {
          const res = await apiFetch<{ message: string; dev_reset_token?: string }>(
            '/auth/password-reset/request',
            { method: 'POST', body: JSON.stringify({ email }) }
          );
          setInfo(
            res.message +
              (res.dev_reset_token ? ` (Dev Preview Token: ${res.dev_reset_token})` : '')
          );
          if (res.dev_reset_token) {
            setResetToken(res.dev_reset_token);
          }
          setResetStep('confirm');
        } else {
          const res = await apiFetch<{ message: string }>('/auth/password-reset/confirm', {
            method: 'POST',
            body: JSON.stringify({ token: resetToken, new_password: newPassword }),
          });
          setInfo(res.message);
          setMode('login');
          setResetStep('request');
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const quickDemoLogin = async (demoEmail: string, demoPassword: string) => {
    setError(null);
    setSubmitting(true);
    try {
      const user = await login(demoEmail, demoPassword);
      navigate(routeForRole(user.role));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Demo login failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-100 flex flex-col justify-center py-10 px-4">
      <div className="max-w-md w-full mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="h-11 w-11 rounded-xl bg-blue-700 text-white font-bold flex items-center justify-center text-lg shadow">
              DM
            </div>
            <div>
              <h1 className="text-2xl font-bold text-slate-900">{t(language, 'appName')}</h1>
              <p className="text-xs text-slate-600">{t(language, 'tagline')}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setLanguage(language === 'en' ? 'te' : 'en')}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-slate-300 text-xs font-semibold text-slate-800 hover:bg-slate-50"
          >
            <Globe className="h-3.5 w-3.5" />
            <span>{language === 'en' ? 'తెలుగు' : 'English'}</span>
          </button>
        </div>

        <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-6 space-y-5">
          <div className="flex rounded-lg bg-slate-100 p-1 text-sm font-medium">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setError(null);
              }}
              className={`flex-1 py-2 rounded-md transition ${
                mode === 'login' ? 'bg-white shadow text-slate-900' : 'text-slate-600'
              }`}
            >
              {t(language, 'signIn')}
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register');
                setError(null);
              }}
              className={`flex-1 py-2 rounded-md transition ${
                mode === 'register' ? 'bg-white shadow text-slate-900' : 'text-slate-600'
              }`}
            >
              {t(language, 'register')}
            </button>
          </div>

          {error && (
            <div role="alert" className="p-3 rounded-lg bg-red-50 border border-red-200 text-red-800 text-sm flex items-start gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {info && (
            <div role="status" className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm">
              {info}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <>
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">
                    {t(language, 'fullName')}
                  </label>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-sm"
                    placeholder="e.g., Lakshmi Narayana"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">
                    {t(language, 'phone')}
                  </label>
                  <input
                    type="tel"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-sm"
                    placeholder="+91 98XXXXXXXX"
                  />
                </div>
              </>
            )}

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                {t(language, 'email')}
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-sm"
                placeholder="name@example.com"
              />
            </div>

            {mode !== 'reset' && (
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  {t(language, 'password')}
                </label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-sm"
                  placeholder="Minimum 8 characters"
                />
              </div>
            )}

            {mode === 'reset' && resetStep === 'confirm' && (
              <>
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">
                    Recovery Token
                  </label>
                  <input
                    type="text"
                    required
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                    className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">
                    New Password
                  </label>
                  <input
                    type="password"
                    required
                    minLength={8}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-sm"
                  />
                </div>
              </>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 px-4 rounded-lg bg-blue-700 hover:bg-blue-800 text-white font-semibold text-sm flex items-center justify-center gap-2 disabled:opacity-60"
            >
              {mode === 'login' ? (
                <Lock className="h-4 w-4" />
              ) : (
                <UserPlus className="h-4 w-4" />
              )}
              <span>
                {submitting
                  ? t(language, 'loading')
                  : mode === 'login'
                  ? t(language, 'signIn')
                  : mode === 'register'
                  ? t(language, 'register')
                  : t(language, 'resetPassword')}
              </span>
            </button>
          </form>

          {mode === 'login' && (
            <div className="text-center">
              <button
                type="button"
                onClick={() => {
                  setMode('reset');
                  setResetStep('request');
                }}
                className="text-xs text-blue-700 hover:underline font-medium"
              >
                {t(language, 'forgotPassword')}
              </button>
            </div>
          )}

          {mode === 'reset' && (
            <div className="text-center">
              <button
                type="button"
                onClick={() => setMode('login')}
                className="text-xs text-slate-600 hover:underline"
              >
                Back to Sign In
              </button>
            </div>
          )}
        </div>

        <div className="bg-amber-50 border border-amber-300 rounded-2xl p-4 space-y-3">
          <div className="flex items-center gap-2 text-amber-950 font-semibold text-sm">
            <ShieldCheck className="h-4 w-4 text-amber-700" />
            <span>Authenticated Demo Environment (Real Accounts)</span>
          </div>
          <p className="text-xs text-amber-900">
            These buttons authenticate against real PostgreSQL demo accounts with Row-Level Security and clearly marked simulated records.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <button
              type="button"
              disabled={submitting}
              onClick={() => void quickDemoLogin('citizen.demo@disastermind.org', 'DemoCitizen#2026!')}
              className="px-3 py-2 rounded-lg bg-white border border-amber-300 hover:bg-amber-100 text-xs font-semibold text-slate-900"
            >
              Demo Citizen
            </button>
            <button
              type="button"
              disabled={submitting}
              onClick={() => void quickDemoLogin('responder.demo@disastermind.org', 'DemoResponder#2026!')}
              className="px-3 py-2 rounded-lg bg-white border border-amber-300 hover:bg-amber-100 text-xs font-semibold text-slate-900"
            >
              Demo Responder
            </button>
            <button
              type="button"
              disabled={submitting}
              onClick={() => void quickDemoLogin('admin.demo@disastermind.org', 'DemoAdmin#2026!')}
              className="px-3 py-2 rounded-lg bg-white border border-amber-300 hover:bg-amber-100 text-xs font-semibold text-slate-900"
            >
              Demo Admin
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
