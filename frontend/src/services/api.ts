/**
 * ATLAS Frontend — API Client
 * Centralized axios client with auth token injection and error handling.
 */
import axios, { AxiosError, AxiosInstance } from 'axios';
import type {
  Assessment,
  ChangeRequest,
  ChangeRequestDetail,
  ConsequencePassport,
  DashboardStats,
  GraphTopology,
  HealthResponse,
  InfrastructureSnapshot,
  TokenResponse,
  User,
} from '@/types';

const BASE_URL = import.meta.env.VITE_API_URL || '';
const API_PREFIX = '/api/v1';

// ─────────────────────────────────────────────
// Axios instance
// ─────────────────────────────────────────────
const client: AxiosInstance = axios.create({
  baseURL: `${BASE_URL}${API_PREFIX}`,
  headers: { 'Content-Type': 'application/json' },
  timeout: 30000,
});

// ── Request interceptor: attach Bearer token ──────────────────────────────────
client.interceptors.request.use((config) => {
  const token = localStorage.getItem('atlas_access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// ── Response interceptor: handle 401 ──────────────────────────────────────────
client.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    if (error.response?.status === 401) {
      // Clear stale tokens and redirect to login
      localStorage.removeItem('atlas_access_token');
      localStorage.removeItem('atlas_refresh_token');
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

// ─────────────────────────────────────────────
// Auth API
// ─────────────────────────────────────────────
export const authApi = {
  login: async (email: string, password: string): Promise<TokenResponse> => {
    const res = await client.post('/auth/login', { email, password });
    return res.data;
  },

  refresh: async (refreshToken: string): Promise<TokenResponse> => {
    const res = await client.post('/auth/refresh', { refresh_token: refreshToken });
    return res.data;
  },

  me: async (): Promise<User> => {
    const res = await client.get('/auth/me');
    return res.data;
  },
};

// ─────────────────────────────────────────────
// Dashboard API
// ─────────────────────────────────────────────
export const dashboardApi = {
  getStats: async (): Promise<DashboardStats> => {
    const res = await client.get('/dashboard/stats');
    return res.data;
  },
};

// ─────────────────────────────────────────────
// Health API
// ─────────────────────────────────────────────
export const healthApi = {
  check: async (): Promise<HealthResponse> => {
    const res = await client.get('/health');
    return res.data;
  },
};

// ─────────────────────────────────────────────
// Changes API
// ─────────────────────────────────────────────
export const changesApi = {
  list: async (): Promise<ChangeRequest[]> => {
    const res = await client.get('/changes/');
    return res.data;
  },

  get: async (id: string): Promise<ChangeRequestDetail> => {
    const res = await client.get(`/changes/${id}`);
    return res.data;
  },

  create: async (data: { title: string; description?: string; terraform_plan: object }): Promise<ChangeRequest> => {
    const res = await client.post('/changes/', data);
    return res.data;
  },

  upload: async (title: string, file: File): Promise<ChangeRequest> => {
    const formData = new FormData();
    formData.append('title', title);
    formData.append('file', file);
    const res = await client.post('/changes/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return res.data;
  },
};

// ─────────────────────────────────────────────
// Infrastructure API
// ─────────────────────────────────────────────
export const infrastructureApi = {
  listSnapshots: async (): Promise<InfrastructureSnapshot[]> => {
    const res = await client.get('/infrastructure/snapshots');
    return res.data;
  },
};

// ─────────────────────────────────────────────
// Graph API
// ─────────────────────────────────────────────
export const graphApi = {
  topology: async (): Promise<GraphTopology> => {
    const res = await client.get('/graph/topology');
    return res.data;
  },
};

// ─────────────────────────────────────────────
// Assessments API
// ─────────────────────────────────────────────
export const assessmentsApi = {
  get: async (id: string): Promise<Assessment> => {
    const res = await client.get(`/assessments/${id}`);
    return res.data;
  },
};

// ─────────────────────────────────────────────
// Passports API
// ─────────────────────────────────────────────
export const passportsApi = {
  list: async (): Promise<ConsequencePassport[]> => {
    const res = await client.get('/passports/');
    return res.data;
  },

  get: async (id: string): Promise<ConsequencePassport> => {
    const res = await client.get(`/passports/${id}`);
    return res.data;
  },
};

// ─────────────────────────────────────────────
// Security API
// ─────────────────────────────────────────────
export const securityApi = {
  findings: async () => {
    const res = await client.get('/security/findings');
    return res.data;
  },
};

// ─────────────────────────────────────────────
// Chaos API
// ─────────────────────────────────────────────
export const chaosApi = {
  experiments: async () => {
    const res = await client.get('/chaos/experiments');
    return res.data;
  },
};

export default client;

