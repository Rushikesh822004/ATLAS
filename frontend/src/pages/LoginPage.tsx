import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Activity,
  AlertCircle,
  Eye,
  EyeOff,
  GitBranch,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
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

export function isTransientConnectionError(err: unknown): boolean {
  if (isTimeoutError(err)) return true
  const axiosErr = err as { response?: { status?: number } } | undefined
  const status = axiosErr?.response?.status
  return !axiosErr?.response || status === 502 || status === 503 || status === 504
}

export function formatHealthError(err: unknown): string {
  const axiosErr = err as { response?: { status?: number; data?: { detail?: unknown } } } | undefined
  const status = axiosErr?.response?.status
  if (isTimeoutError(err)) {
    return 'Backend wake-up timed out. You can still sign in or retry the status check.'
  }
  if (status === 502 || status === 503 || status === 504) {
    return `Backend is waking up or temporarily unavailable (HTTP ${status}).`
  }
  if (status !== undefined && status >= 500) {
    return `Backend health check returned HTTP ${status}.`
  }
  if (!axiosErr?.response) {
    return 'Backend did not respond to background health check.'
  }
  return getApiErrorMessage(err, 'Backend health check failed.')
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
    return 'Login timed out while waiting for the backend server to finish waking up. Please try again.'
  }
  if (status === 502 || status === 503 || status === 504) {
    return `ATLAS backend is waking up or temporarily unavailable (HTTP ${status}). Wait a few seconds and try again.`
  }
  if (status !== undefined && status >= 500) {
    return `ATLAS backend encountered a server error (HTTP ${status}). Please try again.`
  }
  if (!axiosErr?.response) {
    return 'Unable to reach the ATLAS backend API. Check your connection and try again.'
  }
  if (typeof detail === 'string' && detail.trim()) {
    return detail.trim()
  }
  return 'Login failed. Check your credentials.'
}

export function isLoginDisabled(isSubmitting: boolean): boolean {
  return isSubmitting
}

export async function runStartupHealthCheck(
  checkFn: (options?: { timeout?: number; signal?: AbortSignal }) => Promise<{ status?: string }>,
  signal?: AbortSignal
): Promise<{ ok: true } | { ok: false; error: string }> {
  try {
    const res = await checkFn({ timeout: STARTUP_HEALTH_TIMEOUT_MS, signal })
    if (res?.status && res.status !== 'healthy') {
      return { ok: false, error: `Backend status: ${res.status}` }
    }
    return { ok: true }
  } catch (err: unknown) {
    const maybeCanceled = err as { code?: string; name?: string } | undefined
    if (
      maybeCanceled?.code === 'ERR_CANCELED' ||
      maybeCanceled?.name === 'AbortError' ||
      maybeCanceled?.name === 'CanceledError'
    ) {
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
  const [canRetryLogin, setCanRetryLogin] = useState(false)
  const [slowWakeMessage, setSlowWakeMessage] = useState(false)
  const [backendStatus, setBackendStatus] = useState<BackendHealthStatus>(initialBackendStatus)
  const [healthError, setHealthError] = useState(initialHealthError)
  const { login, isLoading } = useAuthStore()
  const navigate = useNavigate()
  const abortControllerRef = useRef<AbortController | null>(null)
  const wakeNoticeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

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
      if (wakeNoticeTimerRef.current) {
        clearTimeout(wakeNoticeTimerRef.current)
      }
    }
  }, [checkBackendHealth, skipAutoHealthCheck])

  const submitLogin = async () => {
    if (isLoading) return
    setError('')
    setCanRetryLogin(false)
    setSlowWakeMessage(false)

    if (wakeNoticeTimerRef.current) {
      clearTimeout(wakeNoticeTimerRef.current)
    }
    wakeNoticeTimerRef.current = setTimeout(() => {
      setSlowWakeMessage(true)
    }, 3000)

    try {
      await login(email, password)
      setBackendStatus('healthy')
      navigate('/dashboard')
    } catch (err: unknown) {
      setError(formatLoginError(err))
      setCanRetryLogin(isTransientConnectionError(err))
    } finally {
      if (wakeNoticeTimerRef.current) {
        clearTimeout(wakeNoticeTimerRef.current)
        wakeNoticeTimerRef.current = null
      }
      setSlowWakeMessage(false)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    await submitLogin()
  }

  const submitDisabled = isLoginDisabled(isLoading)

  return (
    <div className="min-h-screen bg-gray-950 relative overflow-hidden flex items-center justify-center px-4 py-8 sm:px-6 lg:px-8">
      {/* Subtle SaaS ambient background */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top_left,_rgba(99,102,241,0.14),_transparent_50%),radial-gradient(ellipse_at_bottom_right,_rgba(59,130,246,0.08),_transparent_50%)]"
      />

      <div className="relative z-10 w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 items-center animate-fade-in">
        {/* Desktop Brand & Value Context */}
        <div className="hidden lg:flex lg:col-span-6 flex-col justify-center space-y-6 pr-4">
          <div className="flex items-center gap-3.5">
            <div className="inline-flex items-center justify-center w-12 h-12 rounded-xl gradient-atlas shadow-lg shadow-indigo-600/25">
              <Activity className="w-6 h-6 text-white" strokeWidth={2} />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-white">ATLAS</h1>
              <p className="text-xs font-medium text-indigo-400 tracking-wide uppercase">
                Cloud Consequence Intelligence
              </p>
            </div>
          </div>

          <div className="space-y-3">
            <p className="text-3xl font-bold tracking-tight text-white leading-tight text-balance">
              Know the consequences before you change the cloud.
            </p>
            <p className="text-sm text-gray-400 leading-relaxed max-w-md">
              Evaluate Terraform plans, trace blast radius across dependencies, verify security guardrails, and enforce governance before deployment.
            </p>
          </div>

          <div className="space-y-3 pt-2 max-w-md">
            <div className="flex items-start gap-3 p-3 rounded-xl bg-gray-900/50 border border-gray-800/80">
              <GitBranch className="w-4 h-4 text-indigo-400 flex-shrink-0 mt-0.5" />
              <div>
                <p className="text-xs font-semibold text-gray-200">Dependency Graph &amp; Blast Radius</p>
                <p className="text-xs text-gray-500 mt-0.5">
                  Detect single points of failure and cascading downstream impact from plan JSON.
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3 p-3 rounded-xl bg-gray-900/50 border border-gray-800/80">
              <Sparkles className="w-4 h-4 text-blue-400 flex-shrink-0 mt-0.5" />
              <div>
                <p className="text-xs font-semibold text-gray-200">Deterministic Risk &amp; Cost Signals</p>
                <p className="text-xs text-gray-500 mt-0.5">
                  Surface exposure findings, resilience debt, and projected cost deltas pre-apply.
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3 p-3 rounded-xl bg-gray-900/50 border border-gray-800/80">
              <ShieldCheck className="w-4 h-4 text-emerald-400 flex-shrink-0 mt-0.5" />
              <div>
                <p className="text-xs font-semibold text-gray-200">Signed Passports &amp; RBAC Governance</p>
                <p className="text-xs text-gray-500 mt-0.5">
                  Tamper-evident release passports with role-enforced multi-reviewer approvals.
                </p>
              </div>
            </div>
          </div>
        </div>

        {/* Auth Column */}
        <div className="lg:col-span-6 w-full max-w-md mx-auto">
          {/* Mobile / Tablet Compact Header */}
          <div className="lg:hidden text-center mb-6">
            <div className="inline-flex items-center justify-center w-12 h-12 rounded-xl gradient-atlas shadow-lg shadow-indigo-600/25 mb-3">
              <Activity className="w-6 h-6 text-white" strokeWidth={2} />
            </div>
            <span className="block text-2xl font-bold tracking-tight text-white">ATLAS</span>
            <p className="text-xs text-gray-400 mt-1">
              Know the consequences before you change the cloud.
            </p>
          </div>

          {/* Login Card */}
          <div className="bg-gray-900/90 backdrop-blur-sm border border-gray-800 rounded-2xl shadow-2xl shadow-black/50 p-6 sm:p-8">
            <div className="flex items-start justify-between gap-3 mb-6">
              <div>
                <h2 className="text-lg font-semibold text-white tracking-tight">Sign in to ATLAS</h2>
                <p className="text-xs text-gray-400 mt-0.5">Enter your credentials to access your workspace</p>
              </div>

              {/* Subtle Background Connection Pill */}
              <div className="flex-shrink-0 pt-0.5">
                {backendStatus === 'checking' && (
                  <span
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-gray-800/90 border border-gray-700/80 text-[11px] font-medium text-gray-300"
                    data-testid="backend-status-checking"
                    role="status"
                    title="Checking backend availability in the background"
                  >
                    <span className="w-1.5 h-1.5 rounded-full bg-indigo-400 animate-pulse" />
                    Connecting...
                  </span>
                )}

                {backendStatus === 'healthy' && (
                  <span
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-[11px] font-medium text-emerald-300"
                    data-testid="backend-status-healthy"
                    title="Backend API is online"
                  >
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                    Service online
                  </span>
                )}

                {backendStatus === 'unhealthy' && (
                  <button
                    type="button"
                    onClick={() => void checkBackendHealth()}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-500/10 hover:bg-amber-500/20 border border-amber-500/25 text-[11px] font-medium text-amber-300 transition-colors"
                    data-testid="btn-retry-health"
                    title={healthError || 'Backend is waking up or unreachable. Click to retry check.'}
                  >
                    <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />
                    <span data-testid="backend-status-unhealthy">Retry check</span>
                    <RefreshCw className="w-3 h-3" />
                  </button>
                )}
              </div>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label htmlFor="login-email" className="block text-xs font-medium text-gray-300 mb-1.5">
                  Email address
                </label>
                <input
                  id="login-email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="input py-2.5"
                  placeholder="engineer@company.com"
                  required
                />
              </div>

              <div>
                <label htmlFor="login-password" className="block text-xs font-medium text-gray-300 mb-1.5">
                  Password
                </label>
                <div className="relative">
                  <input
                    id="login-password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="input py-2.5 pr-10"
                    placeholder="••••••••"
                    required
                    minLength={8}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-200 transition-colors"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              {error && (
                <div
                  className="p-3 rounded-lg bg-red-500/10 border border-red-500/25 text-red-300 text-xs flex items-start justify-between gap-2.5"
                  role="alert"
                  data-testid="login-error-alert"
                >
                  <div className="flex items-start gap-2">
                    <AlertCircle className="w-4 h-4 text-red-400 flex-shrink-0 mt-0.5" />
                    <span>{error}</span>
                  </div>
                  {canRetryLogin && (
                    <button
                      type="button"
                      onClick={() => void submitLogin()}
                      className="flex-shrink-0 inline-flex items-center gap-1 px-2 py-1 rounded bg-red-500/15 hover:bg-red-500/25 text-red-200 font-medium transition-colors"
                      data-testid="btn-retry-login"
                    >
                      <RefreshCw className="w-3 h-3" /> Retry
                    </button>
                  )}
                </div>
              )}

              <button
                type="submit"
                className="btn-primary w-full justify-center py-2.5 font-semibold shadow-lg shadow-indigo-600/20"
                disabled={submitDisabled}
                data-testid="btn-login-submit"
              >
                {isLoading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    {slowWakeMessage
                      ? 'Waking backend server... Please wait'
                      : backendStatus === 'healthy'
                        ? 'Signing in...'
                        : 'Connecting & signing in...'}
                  </>
                ) : (
                  'Sign In'
                )}
              </button>
            </form>

            {isLoading && slowWakeMessage && (
              <p className="text-[11px] text-center text-indigo-300/80 mt-3" role="status">
                Free-tier backend instances sleep when idle and can take up to 45–60 seconds to wake.
              </p>
            )}
          </div>

          <p className="text-center text-xs text-gray-600 mt-5">
            ATLAS · Cloud Consequence Intelligence
          </p>
        </div>
      </div>
    </div>
  )
}

