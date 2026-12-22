import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Activity, Eye, EyeOff, Loader2 } from 'lucide-react'
import { useAuthStore } from '@/app/store'

export function formatLoginError(err: unknown): string {
  const axiosErr = err as { response?: { status?: number; data?: { detail?: unknown } } }
  const detail = axiosErr?.response?.data?.detail
  const status = axiosErr?.response?.status
  if (typeof detail === 'string' && detail.trim()) {
    return detail
  }
  if (!axiosErr?.response || (status !== undefined && status >= 500)) {
    return 'Cannot reach the ATLAS backend API (port 8080). Verify the backend server is running.'
  }
  return 'Login failed. Check your credentials.'
}

export function LoginPage() {
  const [email, setEmail] = useState('admin@atlas.local')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const { login, isLoading } = useAuthStore()
  const navigate = useNavigate()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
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
          <h2 className="text-base font-semibold text-gray-100 mb-5">Sign in to ATLAS</h2>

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
              <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-red-400 text-xs">
                {error}
              </div>
            )}

            <button type="submit" className="btn-primary w-full justify-center" disabled={isLoading}>
              {isLoading ? (
                <><Loader2 className="w-4 h-4 animate-spin" /> Signing in...</>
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

