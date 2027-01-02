import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Activity, AlertTriangle, CheckCircle2, Eye, EyeOff, Loader2, RefreshCw } from 'lucide-react'
import { useAuthStore } from '@/app/store'
import { healthApi, STARTUP_HEALTH_TIMEOUT_MS } from '@/services/api'
import { getApiErrorMessage } from '@/utils'

export type BackendHealthStatus = 'checking' | 'healthy' | 'unhealthy'

export interface LoginPageProps {
  initialBackendStatus?: BackendHealthStatus
  initialHealthError?: string
  skipAutoHealthCheck?: boolean
}

export function isTimeoutError(err: unknown): boolean {
  const axiosErr = err as { code?: string; message?: string } | undefined
  if (!axiosErr) return false
  if (axiosErr.code === 'ECONNABORTED' || axiosErr.code === 'ETIMEDOUT') {
    return true
  }
  return typeof axiosErr.message === 'string' && /timeout|exceeded/i.test(axiosErr.message)
}

export function formatHealthError(err: unknown): string {
  const axiosErr = err as { response?: { status?: number; data?: { detail?: unknown } } } | undefined
  const status = axiosErr?.response?.status
  if (isTimeoutError(err)) {
    return 'Backend startup timed out while waking up. Wait a moment and click Retry.'
  }
  if (status === 502 || status === 503 || status === 504) {
    return `ATLAS backend is still starting up or temporarily unavailable (HTTP ${status}). Click Retry.`
  }
  if (status !== undefined && status >= 500) {
    return `ATLAS backend reported a server error (HTTP ${status}). Click Retry.`
  }
  if (!axiosErr?.response) {
    return 'Unable to reach the ATLAS backend API. Verify the service is online and click Retry.'
  }
  return getApiErrorMessage(err, 'Backend health check failed. Click Retry to try again.')
}

export function formatLoginError(err: unknown): string {
  const axiosErr = err as { response?: { status?: number; data?: { detail?: unknown } } } | undefined
  const detail = axiosErr?.response?.data?.detail
  const status = axiosErr?.response?.status

  if (status === 401) {
    return typeof detail === 'string' && detail.trim()
      ? detail.trim()
      : 'Invalid email or password.'
  }
  if (status === 422) {
    return getApiErrorMessage(err, 'Please enter a valid email address and password.')
  }
  if (status === 429) {
    return getApiErrorMessage(err, 'Too many login attempts. Please wait a moment and try again.')
  }
  if (isTimeoutError(err)) {
    return 'Login request timed out while waiting for the ATLAS backend API. Please try again.'
  }
  if (status === 502 || status === 503 || status === 504) {
    return `ATLAS backend is waking up or temporarily unavailable (HTTP ${status}). Please wait a moment and try again.`
  }
  if (status !== undefined && status >= 500) {
    return `ATLAS backend encountered a server error (HTTP ${status}). Please try again.`
  }
  if (!axiosErr?.response) {
    return 'Unable to reach the ATLAS backend API. Check your network connection or service status and try again.'
  }
  if (typeof detail === 'string' && detail.trim()) {
    return detail.trim()
  }
  return 'Login failed. Check your credentials.'
}

export function isLoginDisabled(backendStatus: BackendHealthStatus, isSubmitting: boolean): boolean {
  return backendStatus !== 'healthy' || isSubmitting
}

export async function runStartupHealthCheck(
  checkFn: (options?: { timeout?: number; signal?: AbortSignal }) => Promise<{ status?: string }>,
  signal?: AbortSignal
): Promise<{ ok: true } | { ok: false; error: string }> {
  try {
    const res = await checkFn({ timeout: STARTUP_HEALTH_TIMEOUT_MS, signal })
    if (res?.status && res.status !== 'healthy') {
      return { ok: false, error: `ATLAS backend is not ready (status: ${res.status}). Click Retry.` }
    }
    return { ok: true }
  } catch (err: unknown) {
    const maybeCanceled = err as { code?: string; name?: string } | undefined
    if (maybeCanceled?.code === 'ERR_CANCELED' || maybeCanceled?.name === 'AbortError' || maybeCanceled?.name === 'CanceledError') {
      return { ok: false, error: '' }
    }
    return { ok: false, error: formatHealthError(err) }
  }
}

export function LoginPage({
  initialBackendStatus = 'checking',
  initialHealthError = '',
  skipAutoHealthCheck = false,
}: LoginPageProps) {
  const [email, setEmail] = useState('admin@atlas.local')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [backendStatus, setBackendStatus] = useState<BackendHealthStatus>(initialBackendStatus)
  const [healthError, setHealthError] = useState(initialHealthError)
  const { login, isLoading } = useAuthStore()
  const navigate = useNavigate()
  const abortControllerRef = useRef<AbortController | null>(null)

  const checkBackendHealth = useCallback(async () => {
    abortControllerRef.current?.abort()
    const controller = new AbortController()
    abortControllerRef.current = controller

    setBackendStatus('checking')
    setHealthError('')

    const result = await runStartupHealthCheck(healthApi.check, controller.signal)
    if (controller.signal.aborted) {
      return
    }
    if (result.ok) {
      setBackendStatus('healthy')
      setHealthError('')
    } else if (result.error) {
      setBackendStatus('unhealthy')
      setHealthError(result.error)
    }
  }, [])

  useEffect(() => {
    if (skipAutoHealthCheck) {
      return
    }
    void checkBackendHealth()
    return () => {
      abortControllerRef.current?.abort()
    }
  }, [checkBackendHealth, skipAutoHealthCheck])

  const submitDisabled = isLoginDisabled(backendStatus, isLoading)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (backendStatus !== 'healthy') return
    setError('')
    try {
      await login(email, password)
      navigate('/dashboard')
    } catch (err: unknown) {
      setError(formatLoginError(err))
    }
  }

  return (
    <div className="min-h-screen bg-gray-950 flex items-center justify-center p-4">
      <div className="w-full max-w-sm">
        {/* Logo */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-14 h-14 rounded-2xl gradient-atlas mb-4">
            <Activity className="w-7 h-7 text-white" strokeWidth={2} />
          </div>
          <h1 className="text-2xl font-bold text-white">ATLAS</h1>
          <p className="text-sm text-gray-500 mt-1">Know the consequences before you change the cloud.</p>
        </div>

        {/* Login Card */}
        <div className="atlas-card p-6">
          <h2 className="text-base font-semibold text-gray-100 mb-4">Sign in to ATLAS</h2>

          {/* Automatic Backend Health Status */}
          {backendStatus === 'checking' && (
            <div
              className="mb-4 p-3 rounded-lg bg-indigo-500/10 border border-indigo-500/20 text-indigo-200 text-xs flex items-start gap-2.5"
              data-testid="backend-status-checking"
              role="status"
            >
              <Loader2 className="w-4 h-4 animate-spin text-indigo-400 flex-shrink-0 mt-0.5" />
              <div>
                <p className="font-medium">Starting ATLAS backend...</p>
                <p className="text-indigo-300/80 mt-0.5">
                  Checking service health. Cold starts on free hosting may take up to 45–60 seconds.
                </p>
              </div>
            </div>
          )}

          {backendStatus === 'healthy' && (
            <div
              className="mb-4 px-3 py-2 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-center gap-2"
              data-testid="backend-status-healthy"
            >
              <CheckCircle2 className="w-3.5 h-3.5 flex-shrink-0" />
              <span>Backend connected and healthy</span>
            </div>
          )}

          {backendStatus === 'unhealthy' && (
            <div
              className="mb-4 p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-red-300 text-xs space-y-2"
              data-testid="backend-status-unhealthy"
              role="alert"
            >
              <div className="flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5 text-red-400" />
                <span>{healthError || 'Backend health check failed. Click Retry to try again.'}</span>
              </div>
              <button
                type="button"
                onClick={() => void checkBackendHealth()}
                className="btn-secondary text-[11px] py-1 px-2.5 inline-flex items-center gap-1.5"
                data-testid="btn-retry-health"
              >
                <RefreshCw className="w-3 h-3" /> Retry Health Check
              </button>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-gray-400 mb-1.5">Email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="input"
                placeholder="engineer@company.com"
                required
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-gray-400 mb-1.5">Password</label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="input pr-10"
                  placeholder="••••••••"
                  required
                  minLength={8}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-500 hover:text-gray-300"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            {error && (
              <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-red-400 text-xs" role="alert">
                {error}
              </div>
            )}

            <button
              type="submit"
              className="btn-primary w-full justify-center disabled:opacity-50 disabled:cursor-not-allowed"
              disabled={submitDisabled}
              data-testid="btn-login-submit"
            >
              {isLoading ? (
                <><Loader2 className="w-4 h-4 animate-spin" /> Signing in...</>
              ) : backendStatus === 'checking' ? (
                <><Loader2 className="w-4 h-4 animate-spin" /> Sign In (Waiting for Backend...)</>
              ) : (
                'Sign In'
              )}
            </button>
          </form>
        </div>

        <p className="text-center text-xs text-gray-600 mt-6">
          ATLAS v1.0 · Cloud Consequence Intelligence
        </p>
      </div>
    </div>
  )
}

