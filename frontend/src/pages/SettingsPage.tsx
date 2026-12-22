import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  Settings,
  Shield,
  Key,
  Database,
  CheckCircle,
  Activity,
  Server,
  RefreshCw,
  AlertTriangle,
  Users,
  UserPlus,
  Lock,
  Loader2,
} from 'lucide-react'
import { useAuthStore } from '@/app/store'
import { awsApi, healthApi, settingsApi, usersApi } from '@/services/api'
import { ModuleGuide } from '@/components/common/ModuleGuide'
import { cn, getApiErrorMessage } from '@/utils'
import type { User } from '@/types'

export function SettingsPage() {
  const { user } = useAuthStore()
  const navigate = useNavigate()
  const isAdmin = user?.role === 'admin'

  const [defaultRegion, setDefaultRegion] = useState(
    () => localStorage.getItem('atlas_pref_region') || 'us-east-1'
  )
  const [requireChangeDesc, setRequireChangeDesc] = useState(false)
  const [allowEngineerSims, setAllowEngineerSims] = useState(true)
  const [savedNotice, setSavedNotice] = useState<string | null>(null)
  const [settingsError, setSettingsError] = useState<string | null>(null)
  const [savingSettings, setSavingSettings] = useState(false)

  // Admin User Management state
  const [newEmail, setNewEmail] = useState('')
  const [newFullName, setNewFullName] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [newRole, setNewRole] = useState<'admin' | 'engineer' | 'reviewer' | 'viewer'>('reviewer')
  const [userNotice, setUserNotice] = useState<string | null>(null)
  const [userError, setUserError] = useState<string | null>(null)
  const [userBusy, setUserBusy] = useState(false)

  const { data: health, isError: healthError, refetch: refetchHealth } = useQuery({
    queryKey: ['system-health'],
    queryFn: healthApi.check,
    retry: false,
  })

  const {
    data: awsConnData,
    isError: isErrorAwsConn,
  } = useQuery({
    queryKey: ['aws-connections-settings'],
    queryFn: awsApi.connections,
    retry: false,
  })

  const {
    data: platformData,
    isError: isErrorPlatform,
    error: platformError,
    refetch: refetchPlatform,
  } = useQuery({
    queryKey: ['platform-settings'],
    queryFn: settingsApi.getPlatform,
    retry: false,
  })

  const {
    data: usersList,
    isLoading: isLoadingUsers,
    isError: isErrorUsers,
    error: usersError,
    refetch: refetchUsers,
  } = useQuery<User[]>({
    queryKey: ['admin-users'],
    queryFn: usersApi.list,
    enabled: isAdmin,
    retry: false,
  })

  useEffect(() => {
    if (platformData) {
      setDefaultRegion(platformData.default_region)
      setRequireChangeDesc(platformData.require_change_description)
      setAllowEngineerSims(platformData.allow_engineer_simulations)
    }
  }, [platformData])

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isAdmin) return
    setSavingSettings(true)
    setSavedNotice(null)
    setSettingsError(null)
    try {
      await settingsApi.updatePlatform({
        default_region: defaultRegion,
        require_change_description: requireChangeDesc,
        allow_engineer_simulations: allowEngineerSims,
      })
      localStorage.setItem('atlas_pref_region', defaultRegion)
      setSavedNotice('Platform settings saved on backend. Browser UI region preference saved to local storage.')
      await refetchPlatform()
    } catch (err: any) {
      setSettingsError(err?.response?.data?.detail || err?.message || 'Failed to update platform settings.')
    } finally {
      setSavingSettings(false)
    }
  }

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isAdmin || userBusy) return
    setUserBusy(true)
    setUserNotice(null)
    setUserError(null)
    try {
      const created = await usersApi.create({
        email: newEmail.trim(),
        full_name: newFullName.trim(),
        password: newPassword,
        role: newRole,
      })
      setUserNotice(`Created user ${created.email} with role "${created.role.toUpperCase()}".`)
      setNewEmail('')
      setNewFullName('')
      setNewPassword('')
      await refetchUsers()
    } catch (err: any) {
      setUserError(err?.response?.data?.detail || err?.message || 'Failed to create user.')
    } finally {
      setUserBusy(false)
    }
  }

  const handleUpdateUser = async (target: User, patch: { role?: User['role']; is_active?: boolean }) => {
    if (!isAdmin) return
    setUserNotice(null)
    setUserError(null)
    try {
      const updated = await usersApi.update(target.id, patch)
      setUserNotice(`Updated ${updated.email}: role=${updated.role.toUpperCase()}, active=${updated.is_active}.`)
      await refetchUsers()
    } catch (err: any) {
      setUserError(err?.response?.data?.detail || err?.message || 'Failed to update user.')
    }
  }

  return (
    <div className="p-6 max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-xl font-bold text-white flex items-center gap-2">
          <Settings className="w-5 h-5 text-gray-400" />
          Platform Settings &amp; User Role Management
        </h1>
        <p className="text-sm text-gray-500 mt-0.5">
          Manage RBAC users and platform settings (Admin only), or inspect account role and service health.
        </p>
      </div>

      <ModuleGuide
        moduleLabel="Platform Settings & Role-Based Access Control"
        basis="live_db"
        what="Shows your authenticated RBAC role, backend readiness, and (for Admins) tenant user role assignment and platform configuration."
        why="Strict role separation prevents privilege escalation and guarantees that user, AWS connection, and platform controls stay Admin-only."
        how="Admins can create reviewers/engineers, update user roles, and save tenant platform defaults. Non-Admins have read-only profile access."
      />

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
            <span className="badge badge-info uppercase" data-testid="settings-user-role">
              {user?.role || 'viewer'}
            </span>
          </div>
          <div>
            <span className="text-gray-500 block mb-1">User UUID</span>
            <span className="font-mono text-gray-400 truncate block">{user?.id || '—'}</span>
          </div>
        </div>
      </div>

      {/* RBAC Guard Notice for non-Admin users */}
      {!isAdmin && (
        <div
          className="atlas-card p-5 border-amber-500/30 bg-amber-950/20 flex items-start gap-3 text-xs text-amber-200"
          data-testid="settings-admin-restricted"
        >
          <Lock className="w-5 h-5 text-amber-400 flex-shrink-0 mt-0.5" />
          <div className="space-y-1">
            <p className="font-semibold text-amber-300">Admin Privileges Required</p>
            <p>
              Your account has role <strong className="uppercase">{user?.role || 'viewer'}</strong>. Managing users, modifying roles,
              editing platform settings, and changing AWS account connections are restricted to <strong className="text-white">ADMIN</strong> accounts.
            </p>
          </div>
        </div>
      )}

      {/* Admin-Only User & Role Management */}
      {isAdmin && (
        <div className="atlas-card p-5 space-y-4" data-testid="admin-users-panel">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
              <Users className="w-4 h-4 text-indigo-400" /> User &amp; Role Management
            </h2>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
              ADMIN ONLY
            </span>
          </div>

          {userNotice && (
            <div className="p-2.5 rounded bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-300 flex items-center gap-2">
              <CheckCircle className="w-4 h-4 flex-shrink-0" />
              {userNotice}
            </div>
          )}
          {userError && (
            <div className="p-2.5 rounded bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 flex-shrink-0" />
              {userError}
            </div>
          )}

          {/* Create User Form */}
          <form onSubmit={handleCreateUser} className="p-4 rounded-lg bg-gray-950 border border-gray-800 space-y-3 text-xs" data-testid="form-create-user">
            <p className="font-semibold text-gray-300 flex items-center gap-1.5">
              <UserPlus className="w-3.5 h-3.5 text-indigo-400" /> Create Tenant User
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
              <input
                type="text"
                placeholder="Full Name"
                value={newFullName}
                onChange={(e) => setNewFullName(e.target.value)}
                required
                minLength={2}
                className="input text-xs"
                data-testid="input-new-user-name"
              />
              <input
                type="email"
                placeholder="user@atlas.local"
                value={newEmail}
                onChange={(e) => setNewEmail(e.target.value)}
                required
                className="input text-xs"
                data-testid="input-new-user-email"
              />
              <input
                type="password"
                placeholder="Password (min 8 chars)"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
                minLength={8}
                className="input text-xs"
                data-testid="input-new-user-password"
              />
              <select
                value={newRole}
                onChange={(e) => setNewRole(e.target.value as User['role'])}
                className="input text-xs"
                data-testid="select-new-user-role"
              >
                <option value="engineer">Engineer</option>
                <option value="reviewer">Reviewer</option>
                <option value="viewer">Viewer</option>
                <option value="admin">Admin</option>
              </select>
            </div>
            <div className="flex justify-end">
              <button type="submit" disabled={userBusy} className="btn-primary text-xs py-1.5 px-3" data-testid="btn-create-user">
                {userBusy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : 'Add User'}
              </button>
            </div>
          </form>

          {/* Users Table */}
          {isLoadingUsers ? (
            <div className="skeleton h-20 rounded" />
          ) : isErrorUsers ? (
            <div className="p-3 rounded bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center justify-between gap-2" data-testid="settings-users-error">
              <span>Failed to load users: {getApiErrorMessage(usersError, 'User list unavailable.')}</span>
              <button type="button" onClick={() => refetchUsers()} className="btn-secondary text-[11px] py-1 px-2.5">Retry</button>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-[11px] uppercase text-gray-500 border-b border-gray-800">
                  <tr>
                    <th className="py-2 px-2">User</th>
                    <th className="py-2 px-2">Email</th>
                    <th className="py-2 px-2">Role</th>
                    <th className="py-2 px-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-800/60">
                  {usersList?.map((u) => {
                    const isSelf = u.id === user?.id
                    return (
                      <tr key={u.id} data-testid={`user-row-${u.email}`}>
                        <td className="py-2 px-2 text-gray-200 font-medium">
                          {u.full_name} {isSelf && <span className="text-[10px] text-indigo-400">(You)</span>}
                        </td>
                        <td className="py-2 px-2 font-mono text-gray-400">{u.email}</td>
                        <td className="py-2 px-2">
                          <select
                            value={u.role}
                            disabled={isSelf}
                            onChange={(e) => handleUpdateUser(u, { role: e.target.value as User['role'] })}
                            className="input text-xs py-1 px-2 w-auto"
                            aria-label={`Role for ${u.email}`}
                          >
                            <option value="admin">admin</option>
                            <option value="engineer">engineer</option>
                            <option value="reviewer">reviewer</option>
                            <option value="viewer">viewer</option>
                          </select>
                        </td>
                        <td className="py-2 px-2">
                          <button
                            type="button"
                            disabled={isSelf}
                            onClick={() => handleUpdateUser(u, { is_active: !u.is_active })}
                            className={cn(
                              'text-[10px] font-mono px-2 py-0.5 rounded border',
                              u.is_active
                                ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20'
                                : 'bg-red-500/10 text-red-300 border-red-500/20',
                              isSelf && 'opacity-60 cursor-not-allowed'
                            )}
                          >
                            {u.is_active ? 'ACTIVE' : 'DISABLED'}
                          </button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Live Backend Health */}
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

      {/* Admin-Only Platform Settings */}
      {isAdmin && (
        <form onSubmit={handleSave} className="atlas-card p-5 space-y-4" data-testid="admin-platform-settings-form">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
              <Key className="w-4 h-4 text-amber-400" /> Platform &amp; AWS Settings
            </h2>
            <span
              className={cn(
                'text-[10px] font-mono px-2 py-0.5 rounded border',
                isErrorAwsConn
                  ? 'bg-red-500/10 text-red-300 border-red-500/20'
                  : awsConnData?.overall_status === 'CONNECTED'
                  ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20'
                  : 'bg-gray-800 text-gray-400 border-gray-700'
              )}
            >
              {isErrorAwsConn ? 'STATUS UNAVAILABLE' : awsConnData?.overall_status === 'CONNECTED' ? 'LIVE AWS' : 'NOT CONNECTED'}
            </span>
          </div>

          {isErrorPlatform && (
            <div className="p-2.5 rounded-lg bg-red-500/10 border border-red-500/20 text-red-300 text-xs flex items-center justify-between gap-2" data-testid="settings-platform-error">
              <span>Failed to load saved platform settings: {getApiErrorMessage(platformError, 'Unavailable')}</span>
              <button type="button" onClick={() => refetchPlatform()} className="btn-secondary text-[11px] py-1 px-2.5">Retry</button>
            </div>
          )}

          {savedNotice && (
            <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs flex items-center gap-2">
              <CheckCircle className="w-4 h-4 flex-shrink-0" />
              {savedNotice}
            </div>
          )}
          {settingsError && (
            <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-red-400 text-xs flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 flex-shrink-0" />
              {settingsError}
            </div>
          )}

          <p className="text-xs text-gray-400 leading-relaxed">
            Configure tenant platform defaults or manage read-only IAM{' '}
            <strong className="text-gray-200">STS AssumeRole</strong> connections on the{' '}
            <button
              type="button"
              onClick={() => navigate('/infrastructure')}
              className="text-indigo-400 hover:underline font-medium"
            >
              Infrastructure → AWS Connection
            </button>{' '}
            tab (permanent secret keys are never stored in browser state).
          </p>

          <div className="space-y-3 text-xs">
            <div>
              <label className="block font-medium text-gray-400 mb-1">Default Reference Cost Region</label>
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

            <label className="flex items-center gap-2 text-gray-300 cursor-pointer">
              <input
                type="checkbox"
                checked={allowEngineerSims}
                onChange={(e) => setAllowEngineerSims(e.target.checked)}
                className="rounded border-gray-700 bg-gray-900 text-indigo-600"
              />
              Allow Engineer role to execute Counterfactual Simulations
            </label>

            <label className="flex items-center gap-2 text-gray-300 cursor-pointer">
              <input
                type="checkbox"
                checked={requireChangeDesc}
                onChange={(e) => setRequireChangeDesc(e.target.checked)}
                className="rounded border-gray-700 bg-gray-900 text-indigo-600"
              />
              Require change descriptions in team workflows
            </label>
          </div>

          <button type="submit" disabled={savingSettings} className="btn-primary text-xs py-1.5 px-4" data-testid="btn-save-platform-settings">
            {savingSettings ? 'Saving...' : 'Save UI Preference & Platform Settings'}
          </button>
        </form>
      )}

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
