import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api } from '../services/api';

export type AccessTier = 'base' | 'pro';
export type UserRole = 'owner' | 'member' | null;

interface AuthContextValue {
  tier: AccessTier;
  role: UserRole;
  isPro: boolean;
  isOwner: boolean;
  email: string | null;
  name: string | null;
  authConfigured: boolean;
  authLoading: boolean;
  loginModalOpen: boolean;
  openLoginModal: () => void;
  closeLoginModal: () => void;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshAuth: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [tier, setTier] = useState<AccessTier>('base');
  const [role, setRole] = useState<UserRole>(null);
  const [email, setEmail] = useState<string | null>(null);
  const [name, setName] = useState<string | null>(null);
  const [authConfigured, setAuthConfigured] = useState<boolean>(true);
  const [authLoading, setAuthLoading] = useState<boolean>(true);
  const [loginModalOpen, setLoginModalOpen] = useState<boolean>(false);

  const refreshAuth = useCallback(async () => {
    try {
      const me = await api.getAuthMe();
      const nextTier: AccessTier = me?.authenticated && me?.tier === 'pro' ? 'pro' : 'base';
      setTier(nextTier);
      setRole(nextTier === 'pro' ? (me?.role || 'owner') : null);
      setEmail(me?.email || null);
      setName(me?.name || null);
      setAuthConfigured(me?.auth_configured !== false);
    } catch {
      setTier('base');
      setRole(null);
      setEmail(null);
      setName(null);
    } finally {
      setAuthLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshAuth();
  }, [refreshAuth]);

  const login = useCallback(async (submittedEmail: string, password: string) => {
    const res = await api.login(submittedEmail, password);
    if (res?.authenticated && res?.tier === 'pro') {
      setTier('pro');
      setRole(res.role || 'owner');
      setEmail(res.email || submittedEmail);
      setName(res.name || null);
      setLoginModalOpen(false);
    } else {
      throw new Error('Authentication failed');
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      setTier('base');
      setRole(null);
      setEmail(null);
      setName(null);
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        tier,
        role,
        isPro: tier === 'pro',
        isOwner: tier === 'pro' && role === 'owner',
        email,
        name,
        authConfigured,
        authLoading,
        loginModalOpen,
        openLoginModal: () => setLoginModalOpen(true),
        closeLoginModal: () => setLoginModalOpen(false),
        login,
        logout,
        refreshAuth,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return ctx;
}
