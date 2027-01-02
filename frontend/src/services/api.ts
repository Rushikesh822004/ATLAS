/**
 * ATLAS Frontend — API Client
 * Centralized axios client with auth token injection and error handling.
 */
import axios, { AxiosError, AxiosInstance } from 'axios';
import type {
  ActualBillingResponse,
  Assessment,
  AssessmentComparison,
  AuditEventItem,
  AWSConnectionItem,
  AWSConnectionsResponse,
  AWSDiscoveryResult,
  ChangeCostReport,
  ChangeRequest,
  ChangeRequestDetail,
  ChaosExperiment,
  ChaosSandboxStatus,
  CloudWatchMetricsResponse,
  ConsequencePassport,
  CostSummaryResponse,
  DashboardStats,
  DebtStatus,
  DemoScenario,
  GovernanceApprovalRecord,
  GovernanceEligibility,
  GovernancePolicyConfig,
  GraphTopology,
  HealthResponse,
  InfrastructureResource,
  InfrastructureSnapshot,
  MemoryHistoryItem,
  MinimalVerificationResponse,
  PlatformSettings,
  RecoveryEvidenceItem,
  RecoveryObjective,
  ResilienceDebtItem,
  SecurityFindingItem,
  SimulationScenarioItem,
  TamperVerificationResult,
  TokenResponse,
  User,
} from '@/types';

const BASE_URL = (import.meta as unknown as { env: Record<string, string> }).env?.VITE_API_URL || '';
const API_PREFIX = '/api/v1';

export const ACCESS_TOKEN_KEY = 'atlas_access_token';
export const REFRESH_TOKEN_KEY = 'atlas_refresh_token';
export const AUTH_STORE_KEY = 'atlas-auth';

export function getStoredAccessToken(): string | null {
  return localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function getStoredRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function setStoredTokens(accessToken: string, refreshToken: string): void {
  localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
  localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
}

export function clearStoredAuth(): void {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
  localStorage.removeItem(AUTH_STORE_KEY);
}

type AuthLifecycleHandlers = {
  onTokensUpdated?: (tokens: TokenResponse) => void;
  onSessionCleared?: () => void;
};

let lifecycleHandlers: AuthLifecycleHandlers = {};

export function registerAuthLifecycleHandlers(handlers: AuthLifecycleHandlers): void {
  lifecycleHandlers = handlers;
}

export const DEFAULT_API_TIMEOUT_MS = 30000;
export const STARTUP_HEALTH_TIMEOUT_MS = 65000;
export const AUTH_LOGIN_TIMEOUT_MS = 65000;

export const client: AxiosInstance = axios.create({
  baseURL: `${BASE_URL}${API_PREFIX}`,
  headers: { 'Content-Type': 'application/json' },
  timeout: DEFAULT_API_TIMEOUT_MS,
});

client.interceptors.request.use((config) => {
  const token = getStoredAccessToken();
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

let refreshPromise: Promise<TokenResponse> | null = null;

function isAuthLifecycleBypassUrl(url?: string): boolean {
  if (!url) return false;
  return url.includes('/auth/login') || url.includes('/auth/refresh') || url.includes('/auth/logout');
}

function redirectToLoginIfNeeded(): void {
  if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
    window.location.href = '/login';
  }
}

client.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as (typeof error.config & { _retry?: boolean }) | undefined;
    if (error.response?.status !== 401 || !originalRequest) {
      return Promise.reject(error);
    }

    // Never recursively refresh /auth/login, /auth/refresh, or /auth/logout, and never retry twice
    if (isAuthLifecycleBypassUrl(originalRequest.url) || originalRequest._retry) {
      if (originalRequest._retry || originalRequest.url?.includes('/auth/refresh')) {
        lifecycleHandlers.onSessionCleared?.();
        clearStoredAuth();
        redirectToLoginIfNeeded();
      }
      return Promise.reject(error);
    }

    const currentRefreshToken = getStoredRefreshToken();
    if (!currentRefreshToken) {
      lifecycleHandlers.onSessionCleared?.();
      clearStoredAuth();
      redirectToLoginIfNeeded();
      return Promise.reject(error);
    }

    originalRequest._retry = true;

    try {
      if (!refreshPromise) {
        refreshPromise = authApi
          .refresh(currentRefreshToken)
          .then((tokens) => {
            setStoredTokens(tokens.access_token, tokens.refresh_token);
            lifecycleHandlers.onTokensUpdated?.(tokens);
            return tokens;
          })
          .finally(() => {
            refreshPromise = null;
          });
      }

      const tokens = await refreshPromise;
      originalRequest.headers = originalRequest.headers || {};
      originalRequest.headers.Authorization = `Bearer ${tokens.access_token}`;
      return client(originalRequest);
    } catch (refreshError) {
      lifecycleHandlers.onSessionCleared?.();
      clearStoredAuth();
      redirectToLoginIfNeeded();
      return Promise.reject(refreshError);
    }
  }
);

export const authApi = {
  login: async (email: string, password: string): Promise<TokenResponse> => {
    const res = await client.post('/auth/login', { email, password }, { timeout: AUTH_LOGIN_TIMEOUT_MS });
    return res.data;
  },
  refresh: async (refreshToken: string): Promise<TokenResponse> => {
    const res = await client.post('/auth/refresh', { refresh_token: refreshToken });
    return res.data;
  },
  logout: async (refreshToken?: string): Promise<{ message: string }> => {
    const res = await client.post('/auth/logout', { refresh_token: refreshToken });
    return res.data;
  },
  me: async (): Promise<User> => {
    const res = await client.get('/auth/me');
    return res.data;
  },
};

export const usersApi = {
  list: async (): Promise<User[]> => {
    const res = await client.get('/users/');
    return res.data;
  },
  create: async (data: {
    email: string;
    full_name: string;
    password: string;
    role: 'admin' | 'engineer' | 'reviewer' | 'viewer';
  }): Promise<User> => {
    const res = await client.post('/users/', data);
    return res.data;
  },
  update: async (
    userId: string,
    data: { full_name?: string; role?: 'admin' | 'engineer' | 'reviewer' | 'viewer'; is_active?: boolean }
  ): Promise<User> => {
    const res = await client.patch(`/users/${userId}`, data);
    return res.data;
  },
};

export const settingsApi = {
  getPlatform: async (): Promise<PlatformSettings> => {
    const res = await client.get('/settings/platform');
    return res.data;
  },
  updatePlatform: async (data: {
    default_region: string;
    require_change_description: boolean;
    allow_engineer_simulations: boolean;
  }): Promise<PlatformSettings> => {
    const res = await client.put('/settings/platform', data);
    return res.data;
  },
};

export const dashboardApi = {
  getStats: async (includeDemo: boolean = false): Promise<DashboardStats> => {
    const res = await client.get(`/dashboard/stats?include_demo=${includeDemo}`);
    return res.data;
  },
};

export const healthApi = {
  check: async (options?: { timeout?: number; signal?: AbortSignal }): Promise<HealthResponse> => {
    const res = await client.get('/health', {
      timeout: options?.timeout ?? STARTUP_HEALTH_TIMEOUT_MS,
      signal: options?.signal,
    });
    return res.data;
  },
};

export const changesApi = {
  list: async (): Promise<ChangeRequest[]> => {
    const res = await client.get('/changes/');
    return res.data;
  },
  scenarios: async (): Promise<{ scenarios: DemoScenario[]; total: number }> => {
    const res = await client.get('/changes/scenarios');
    return res.data;
  },
  get: async (id: string): Promise<ChangeRequestDetail> => {
    const res = await client.get(`/changes/${id}`);
    return res.data;
  },
  create: async (data: {
    title: string;
    description?: string;
    terraform_plan: object;
    force_reanalysis?: boolean;
  }): Promise<ChangeRequest> => {
    const res = await client.post('/changes/', data);
    return res.data;
  },
  upload: async (title: string, file: File, forceReanalysis?: boolean): Promise<ChangeRequest> => {
    const formData = new FormData();
    formData.append('title', title);
    formData.append('file', file);
    if (forceReanalysis) {
      formData.append('force_reanalysis', 'true');
    }
    const res = await client.post('/changes/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return res.data;
  },
};

export const infrastructureApi = {
  listSnapshots: async (): Promise<InfrastructureSnapshot[]> => {
    const res = await client.get('/infrastructure/snapshots');
    return res.data;
  },
  triggerSnapshot: async (name?: string): Promise<InfrastructureSnapshot> => {
    const res = await client.post('/infrastructure/snapshots/trigger', null, { params: { name } });
    return res.data;
  },
  getResources: async (snapshotId: string): Promise<InfrastructureResource[]> => {
    const res = await client.get(`/infrastructure/snapshots/${snapshotId}/resources`);
    return res.data;
  },
  getTopology: async (snapshotId: string): Promise<GraphTopology> => {
    const res = await client.get(`/infrastructure/snapshots/${snapshotId}/topology`);
    return res.data;
  },
};

export const memoryApi = {
  history: async (q?: string, riskLevel?: string): Promise<{ items: MemoryHistoryItem[]; total: number }> => {
    const params = new URLSearchParams();
    if (q) params.append('q', q);
    if (riskLevel && riskLevel !== 'all') params.append('risk_level', riskLevel);
    const qs = params.toString();
    const res = await client.get(`/memory/history${qs ? `?${qs}` : ''}`);
    return res.data;
  },
  compare: async (baseChangeId: string, targetChangeId: string): Promise<AssessmentComparison> => {
    const res = await client.get('/memory/compare', {
      params: { base_change_id: baseChangeId, target_change_id: targetChangeId },
    });
    return res.data;
  },
  auditEvents: async (): Promise<{ events: AuditEventItem[]; total: number }> => {
    const res = await client.get('/memory/audit-events');
    return res.data;
  },
};

export const graphApi = {
  topology: async (changeId?: string): Promise<GraphTopology> => {
    const res = await client.get('/graph/topology', { params: changeId ? { change_id: changeId } : undefined });
    return res.data;
  },
};

export const assessmentsApi = {
  get: async (id: string): Promise<Assessment> => {
    const res = await client.get(`/assessments/${id}`);
    return res.data;
  },
};

export const passportsApi = {
  list: async (): Promise<ConsequencePassport[]> => {
    const res = await client.get('/passports/');
    return res.data;
  },
  get: async (id: string): Promise<ConsequencePassport> => {
    const res = await client.get(`/passports/${id}`);
    return res.data;
  },
  generate: async (changeId: string): Promise<{
    message: string;
    passport_id: string;
    passport_number: string;
    content_hash: string;
    signature?: string;
    status: string;
  }> => {
    const res = await client.post(`/passports/generate/${changeId}`);
    return res.data;
  },
  verify: async (passportId: string): Promise<MinimalVerificationResponse> => {
    const res = await client.get(`/passports/${passportId}/verify`);
    return res.data;
  },
  verifyTamper: async (passportId: string, modifiedRiskScore: number = 0): Promise<TamperVerificationResult> => {
    const res = await client.post(`/passports/${passportId}/verify-tamper`, {
      modified_risk_score: modifiedRiskScore,
    });
    return res.data;
  },
  downloadPdf: async (passportId: string): Promise<Blob> => {
    const res = await client.get(`/passports/${passportId}/pdf`, { responseType: 'blob' });
    return res.data;
  },
};

export const resilienceApi = {
  listDebt: async (changeRequestId?: string, statusFilter?: string): Promise<ResilienceDebtItem[]> => {
    const params = new URLSearchParams();
    if (changeRequestId && changeRequestId !== 'all') params.append('change_request_id', changeRequestId);
    if (statusFilter && statusFilter !== 'all') params.append('status_filter', statusFilter);
    const qs = params.toString();
    const res = await client.get(`/resilience/debt${qs ? `?${qs}` : ''}`);
    return res.data;
  },
  updateStatus: async (debtId: string, status: DebtStatus, notes?: string): Promise<ResilienceDebtItem> => {
    const res = await client.put(`/resilience/debt/${debtId}/status`, { status, resolution_notes: notes });
    return res.data;
  },
};

export const securityApi = {
  findings: async (
    includeResolved: boolean = false,
    changeRequestId?: string,
    detectionSource?: string
  ): Promise<SecurityFindingItem[]> => {
    const params = new URLSearchParams();
    if (includeResolved) params.append('include_resolved', 'true');
    if (changeRequestId && changeRequestId !== 'all') params.append('change_request_id', changeRequestId);
    if (detectionSource && detectionSource !== 'all') params.append('detection_source', detectionSource);
    const qs = params.toString();
    const res = await client.get(`/security/findings${qs ? `?${qs}` : ''}`);
    return res.data;
  },
  resolve: async (findingId: string): Promise<SecurityFindingItem> => {
    const res = await client.put(`/security/findings/${findingId}/resolve`);
    return res.data;
  },
};

export const simulationsApi = {
  compare: async (data: Record<string, unknown>) => {
    const res = await client.post('/simulations/compare', data);
    return res.data;
  },
  getHistory: async (): Promise<SimulationScenarioItem[]> => {
    const res = await client.get('/simulations/history');
    return res.data;
  },
};

export const chaosApi = {
  sandboxStatus: async (): Promise<ChaosSandboxStatus> => {
    const res = await client.get('/chaos/sandbox-status');
    return res.data;
  },
  objectives: async (): Promise<RecoveryObjective[]> => {
    const res = await client.get('/chaos/objectives');
    return res.data;
  },
  createObjective: async (data: {
    service_name: string;
    max_mttd_seconds: number;
    max_mttr_seconds: number;
    min_availability_percent: number;
  }): Promise<RecoveryObjective> => {
    const res = await client.post('/chaos/objectives', data);
    return res.data;
  },
  experiments: async (changeRequestId?: string): Promise<ChaosExperiment[]> => {
    const res = await client.get('/chaos/experiments', {
      params: changeRequestId && changeRequestId !== 'all' ? { change_request_id: changeRequestId } : undefined,
    });
    return res.data;
  },
  createExperiment: async (data: {
    name: string;
    experiment_type: string;
    target_resource?: string;
    duration_seconds?: number;
    parameters?: Record<string, unknown>;
    change_request_id?: string;
    objective_id?: string;
    execution_mode?: 'SIMULATED' | 'ISOLATED_SANDBOX';
    confirm_execution?: boolean;
    auto_execute?: boolean;
  }): Promise<ChaosExperiment> => {
    const res = await client.post('/chaos/experiments', data);
    return res.data;
  },
  executeExperiment: async (id: string, confirmExecution: boolean = true): Promise<ChaosExperiment> => {
    const res = await client.post(`/chaos/experiments/${id}/execute`, null, {
      params: { confirm_execution: confirmExecution },
    });
    return res.data;
  },
  abortExperiment: async (id: string, reason?: string): Promise<{ message: string; id: string; status: string }> => {
    const res = await client.post(`/chaos/experiments/${id}/abort`, null, { params: { reason } });
    return res.data;
  },
  getRecoveryEvidence: async (experimentId: string): Promise<RecoveryEvidenceItem[]> => {
    const res = await client.get(`/chaos/experiments/${experimentId}/recovery`);
    return res.data;
  },
};

export const governanceApi = {
  getPolicy: async (): Promise<GovernancePolicyConfig> => {
    const res = await client.get('/governance/policy');
    return res.data;
  },
  submitApproval: async (data: { passport_id: string; decision: string; comments?: string }) => {
    const res = await client.post('/governance/approvals', data);
    return res.data;
  },
  checkEligibility: async (changeId: string): Promise<GovernanceEligibility> => {
    const res = await client.get(`/governance/eligibility/${changeId}`);
    return res.data;
  },
  listApprovals: async (passportId?: string): Promise<{ approvals: GovernanceApprovalRecord[]; total: number }> => {
    const res = await client.get('/governance/approvals', {
      params: passportId ? { passport_id: passportId } : undefined,
    });
    return res.data;
  },
};

export const awsApi = {
  connections: async (): Promise<AWSConnectionsResponse> => {
    const res = await client.get('/aws/connections');
    return res.data;
  },
  createConnection: async (data: {
    name: string;
    region: string;
    connection_mode: 'sts_assume_role' | 'ambient_iam';
    role_arn?: string;
    external_id?: string;
  }): Promise<AWSConnectionItem> => {
    const res = await client.post('/aws/connections', data);
    return res.data;
  },
  validateConnection: async (connId: string): Promise<{ connected: boolean; connection: AWSConnectionItem; reason?: string }> => {
    const res = await client.post(`/aws/connections/${connId}/validate`);
    return res.data;
  },
  discover: async (connId: string, snapshotName?: string): Promise<AWSDiscoveryResult> => {
    const res = await client.post(`/aws/connections/${connId}/discover`, null, {
      params: snapshotName ? { snapshot_name: snapshotName } : undefined,
    });
    return res.data;
  },
  getMetrics: async (connId: string, lookbackMinutes: number = 60): Promise<CloudWatchMetricsResponse> => {
    const res = await client.get(`/aws/connections/${connId}/metrics`, {
      params: { lookback_minutes: lookbackMinutes },
    });
    return res.data;
  },
  deleteConnection: async (connId: string): Promise<{ deleted: boolean; id: string }> => {
    const res = await client.delete(`/aws/connections/${connId}`);
    return res.data;
  },
};

export const costApi = {
  getSummary: async (region?: string, changeId?: string): Promise<CostSummaryResponse> => {
    const params: Record<string, string> = {};
    if (region) params.region = region;
    if (changeId) params.change_id = changeId;
    const res = await client.get('/cost/summary', {
      params: Object.keys(params).length > 0 ? params : undefined,
    });
    return res.data;
  },
  getByChangeId: async (changeId: string, region?: string): Promise<ChangeCostReport> => {
    const res = await client.get(`/cost/changes/${changeId}`, {
      params: region ? { region } : undefined,
    });
    return res.data;
  },
  getActualBilling: async (connectionId?: string): Promise<ActualBillingResponse> => {
    const res = await client.get('/cost/actual-billing', {
      params: connectionId ? { connection_id: connectionId } : undefined,
    });
    return res.data;
  },
};

export default client;
