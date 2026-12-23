/**
 * ATLAS Frontend — Zustand Auth Store
 */
import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { User } from '@/types';
import {
  authApi,
  clearStoredAuth,
  getStoredAccessToken,
  getStoredRefreshToken,
  registerAuthLifecycleHandlers,
  setStoredTokens,
} from '@/services/api';

interface AuthState {
  user: User | null;
  accessToken: string | null;
  refreshToken: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  loadUser: () => Promise<void>;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      user: null,
      accessToken: null,
      refreshToken: null,
      isAuthenticated: false,
      isLoading: false,

      login: async (email: string, password: string) => {
        set({ isLoading: true });
        try {
          const tokens = await authApi.login(email, password);
          setStoredTokens(tokens.access_token, tokens.refresh_token);
          set({
            accessToken: tokens.access_token,
            refreshToken: tokens.refresh_token,
            isAuthenticated: true,
          });
          // Load user profile
          const user = await authApi.me();
          set({ user });
        } finally {
          set({ isLoading: false });
        }
      },

      logout: async () => {
        const refreshToken = getStoredRefreshToken() || get().refreshToken || undefined;
        const accessToken = getStoredAccessToken() || get().accessToken;
        try {
          if (accessToken) {
            await authApi.logout(refreshToken);
          }
        } catch {
          // Complete local logout even when backend is unavailable
        } finally {
          set({ user: null, accessToken: null, refreshToken: null, isAuthenticated: false });
          clearStoredAuth();
        }
      },

      loadUser: async () => {
        const token = getStoredAccessToken();
        if (!token) {
          set({ user: null, accessToken: null, refreshToken: null, isAuthenticated: false });
          clearStoredAuth();
          return;
        }
        try {
          const user = await authApi.me();
          set({
            user,
            isAuthenticated: true,
            accessToken: getStoredAccessToken(),
            refreshToken: getStoredRefreshToken(),
          });
        } catch {
          set({ user: null, accessToken: null, refreshToken: null, isAuthenticated: false });
          clearStoredAuth();
        }
      },
    }),
    {
      name: 'atlas-auth',
      partialize: (state) => ({
        isAuthenticated: state.isAuthenticated,
      }),
    }
  )
);

registerAuthLifecycleHandlers({
  onTokensUpdated: (tokens) => {
    useAuthStore.setState({
      accessToken: tokens.access_token,
      refreshToken: tokens.refresh_token,
      isAuthenticated: true,
    });
  },
  onSessionCleared: () => {
    useAuthStore.setState({
      user: null,
      accessToken: null,
      refreshToken: null,
      isAuthenticated: false,
    });
  },
});

