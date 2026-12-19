import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Settings, Shield, Key, Database, CheckCircle, Activity, Server, RefreshCw, AlertTriangle } from 'lucide-react'
import { useAuthStore } from '@/app/store'
import { awsApi, healthApi } from '@/services/api'
import { ModuleGuide } from '@/components/common/ModuleGuide'
import { cn } from '@/utils'

export function SettingsPage() {
  const { user } = useAuthStore()
  const navigate = useNavigate()
  const [defaultRegion, setDefaultRegion] = useState(
    () => localStorage.getItem('atlas_pref_region') || 'us-east-1'
  )
  const [savedNotice, setSavedNotice] = useState(false)

  const { data: health, isError: healthError, refetch: refetchHealth } = useQuery({
    queryKey: ['system-health'],
    queryFn: healthApi.check,
    retry: false,
  })

  const { data: awsConnData } = useQuery({
    queryKey: ['aws-connections-settings'],
    queryFn: awsApi.connections,
    retry: false,
  })

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault()
    localStorage.setItem('atlas_pref_region', defaultRegion)
    setSavedNotice(true)
    setTimeout(() => setSavedNotice(false), 3000)
  }

  return (
    <div className="p-6 max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-xl font-bold text-white flex items-center gap-2">
          <Settings className="w-5 h-5 text-gray-400" />
          Platform Settings &amp; Environment Status
        </h1>
        <p className="text-sm text-gray-500 mt-0.5">
          View your account RBAC role, backend service health, and safety guardrails.
        </p>
      </div>

      <ModuleGuide
        moduleLabel="Platform Settings & System Guardrails"
        basis="live_db"
        what="Displays your RBAC user role, backend API health, UI pricing region preference, and AWS integration boundary."
        why="Verifying role permissions, backend readiness, and read-only cloud guardrails ensures operators know which actions are permitted."
        how="Confirm your role and backend health below, pick a default AWS region for Cost estimates, or configure STS AssumeRole in Infrastructure."
      />

      {savedNotice && (
        <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs flex items-center gap-2">
          <CheckCircle className="w-4 h-4 flex-shrink-0" />
          Browser UI region preference saved to local storage. (Server secrets &amp; AWS credentials are managed exclusively via environment variables in `.env`.)
        </div>
      )}

      {/* Account Profile */}
      <div className="atlas-card p-5 space-y-4">
        <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
          <Shield className="w-4 h-4 text-indigo-400" /> User Profile &amp; RBAC Role
        </h2>
        <div className="grid grid-cols-2 gap-4 text-xs">
          <div>
            <span className="text-gray-500 block mb-1">Full Name</span>
            <span className="text-gray-200 font-medium">{user?.full_name || 'System Operator'}</span>
          </div>
          <div>
            <span className="text-gray-500 block mb-1">Email Address</span>
            <span className="text-gray-200 font-medium">{user?.email || '—'}</span>
          </div>
          <div>
            <span className="text-gray-500 block mb-1">Role / Permissions</span>
            <span className="badge badge-info capitalize">{user?.role || 'viewer'}</span>
          </div>
          <div>
            <span className="text-gray-500 block mb-1">User UUID</span>
            <span className="font-mono text-gray-400 truncate block">{user?.id || '—'}</span>
          </div>
        </div>
      </div>

      {/* Live Backend Health & AWS Boundary */}
      <div className="atlas-card p-5 space-y-4">
        <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
          <Activity className="w-4 h-4 text-emerald-400" /> Live Backend Health
        </h2>
        {health ? (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            <div className="p-3 rounded bg-gray-950 border border-gray-800">
              <span className="text-gray-500 block text-[10px]">API Status</span>
              <span className="font-semibold text-emerald-400 uppercase">{health.status} (v{health.version})</span>
            </div>
            <div className="p-3 rounded bg-gray-950 border border-gray-800">
              <span className="text-gray-500 block text-[10px]">Environment</span>
              <span className="font-mono text-gray-200">{health.environment}</span>
            </div>
            <div className="p-3 rounded bg-gray-950 border border-gray-800">
              <span className="text-gray-500 block text-[10px]">Database Latency</span>
              <span className="font-mono text-indigo-300">{health.services?.database?.latency_ms ?? '—'} ms</span>
            </div>
          </div>
        ) : healthError ? (
          <div className="p-3 rounded bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center justify-between gap-2" data-testid="settings-health-error">
            <span className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 flex-shrink-0" />
              Backend health check failed. Verify the API server is running on port 8080.
            </span>
            <button type="button" onClick={() => refetchHealth()} className="btn-secondary text-[11px] py-1 px-2.5 flex items-center gap-1">
              <RefreshCw className="w-3 h-3" /> Retry
            </button>
          </div>
        ) : (
          <p className="text-xs text-gray-500">Checking backend health...</p>
        )}
      </div>

      {/* UI Preferences */}
      <form onSubmit={handleSave} className="atlas-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
            <Key className="w-4 h-4 text-amber-400" /> AWS Integration &amp; UI Preferences
          </h2>
          <span
            className={cn(
              'text-[10px] font-mono px-2 py-0.5 rounded border',
              awsConnData?.overall_status === 'CONNECTED'
                ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20'
                : 'bg-gray-800 text-gray-400 border-gray-700'
            )}
          >
            {awsConnData?.overall_status === 'CONNECTED' ? 'LIVE AWS' : 'NOT CONNECTED'}
          </span>
        </div>
        <p className="text-xs text-gray-400 leading-relaxed">
          ATLAS runs in offline/local demonstration mode without AWS credentials. For live read-only discovery, configure an IAM{' '}
          <strong className="text-gray-200">STS AssumeRole</strong> connection on the{' '}
          <button
            type="button"
            onClick={() => navigate('/infrastructure')}
            className="text-indigo-400 hover:underline font-medium"
          >
            Infrastructure → AWS Connection
          </button>{' '}
          tab (permanent secret keys are never stored in browser state).
        </p>

        <div>
          <label className="block text-xs font-medium text-gray-400 mb-1">Default Reference Cost Region</label>
          <select
            value={defaultRegion}
            onChange={(e) => setDefaultRegion(e.target.value)}
            className="input text-xs"
          >
            <option value="us-east-1">US East (N. Virginia) [us-east-1]</option>
            <option value="us-west-2">US West (Oregon) [us-west-2]</option>
            <option value="eu-west-1">EU (Ireland) [eu-west-1]</option>
            <option value="eu-central-1">EU (Frankfurt) [eu-central-1]</option>
            <option value="ap-south-1">Asia Pacific (Mumbai) [ap-south-1]</option>
          </select>
        </div>

        <button type="submit" className="btn-primary text-xs py-1.5 px-4">
          Save UI Preference
        </button>
      </form>

      {/* Governance Policies */}
      <div className="atlas-card p-5 space-y-3">
        <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
          <Database className="w-4 h-4 text-emerald-400" /> Server-Enforced Governance Policies
        </h2>
        <div className="space-y-2 text-xs">
          <div className="flex items-center justify-between p-2.5 rounded bg-gray-950 border border-gray-800">
            <div>
              <p className="font-medium text-gray-200">Two-Person Approval for High/Critical Changes</p>
              <p className="text-[11px] text-gray-500">Changes with risk score ≥ 30 (High or Critical) require 2 distinct reviewer signatures.</p>
            </div>
            <span className="badge badge-healthy">ENFORCED IN BACKEND</span>
          </div>

          <div className="flex items-center justify-between p-2.5 rounded bg-gray-950 border border-gray-800">
            <div>
              <p className="font-medium text-gray-200">Zero Automated Infrastructure Mutation</p>
              <p className="text-[11px] text-gray-500">ATLAS analyzes Terraform plan JSON and authorizes Passports; it never executes terraform apply.</p>
            </div>
            <span className="badge badge-healthy flex items-center gap-1">
              <Server className="w-3 h-3" /> READ-ONLY SAFE
            </span>
          </div>
        </div>
      </div>
    </div>
  )
}
