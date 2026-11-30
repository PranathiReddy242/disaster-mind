import React, { createContext, useContext, useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';
import type { Language } from '@/i18n/translations';

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  role: 'citizen' | 'responder' | 'admin';
  preferred_language: Language;
  assigned_zone: string | null;
  is_demo: boolean;
  is_active: boolean;
  created_at: string;
}

interface AuthContextValue {
  user: UserProfile | null;
  loading: boolean;
  language: Language;
  dataOrigin: 'live' | 'demo';
  setLanguage: (lang: Language) => void;
  setDataOrigin: (origin: 'live' | 'demo') => void;
  login: (email: string, password: string) => Promise<UserProfile>;
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    phone?: string;
    preferred_language: Language;
  }) => Promise<UserProfile>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [language, setLanguageState] = useState<Language>('en');
  const [dataOrigin, setDataOrigin] = useState<'live' | 'demo'>('demo');

  const refreshUser = async () => {
    const token = sessionStorage.getItem('dm_access_token');
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const profile = await apiFetch<UserProfile>('/auth/me');
      setUser(profile);
      setLanguageState(profile.preferred_language || 'en');
      if (!profile.is_demo) {
        setDataOrigin('live');
      }
    } catch {
      sessionStorage.removeItem('dm_access_token');
      sessionStorage.removeItem('dm_refresh_token');
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void refreshUser();
  }, []);

  const setLanguage = (lang: Language) => {
    setLanguageState(lang);
    if (user) {
      void apiFetch('/auth/me', {
        method: 'PATCH',
        body: JSON.stringify({ preferred_language: lang }),
      }).catch(() => {});
    }
  };

  const login = async (email: string, password: string): Promise<UserProfile> => {
    const res = await apiFetch<{
      access_token: string;
      refresh_token: string;
      user: UserProfile;
    }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    sessionStorage.setItem('dm_access_token', res.access_token);
    sessionStorage.setItem('dm_refresh_token', res.refresh_token);
    setUser(res.user);
    setLanguageState(res.user.preferred_language || 'en');
    setDataOrigin(res.user.is_demo ? 'demo' : 'live');
    return res.user;
  };

  const register = async (payload: {
    email: string;
    password: string;
    full_name: string;
    phone?: string;
    preferred_language: Language;
  }): Promise<UserProfile> => {
    const res = await apiFetch<{
      access_token: string;
      refresh_token: string;
      user: UserProfile;
    }>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    sessionStorage.setItem('dm_access_token', res.access_token);
    sessionStorage.setItem('dm_refresh_token', res.refresh_token);
    setUser(res.user);
    setLanguageState(res.user.preferred_language || 'en');
    setDataOrigin('live');
    return res.user;
  };

  const logout = async () => {
    const refresh = sessionStorage.getItem('dm_refresh_token');
    if (refresh) {
      await apiFetch('/auth/logout', {
        method: 'POST',
        body: JSON.stringify({ refresh_token: refresh }),
      }).catch(() => {});
    }
    sessionStorage.removeItem('dm_access_token');
    sessionStorage.removeItem('dm_refresh_token');
    setUser(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        language,
        dataOrigin,
        setLanguage,
        setDataOrigin,
        login,
        register,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
