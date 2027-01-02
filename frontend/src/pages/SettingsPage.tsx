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

export interface CreateUserFieldErrors {
  full_name?: string
  email?: string
  password?: string
  role?: string
}

export interface CreateUserFormValues {
  full_name: string
  email: string
  password: string
  role: User['role']
}

export interface CreateUserSubmissionResult {
  ok: boolean
  fieldErrors: CreateUserFieldErrors
  formError: string | null
  notice: string | null
  resetFields: boolean
  createdUser?: User
}

export const PASSWORD_REQUIREMENTS = [
  { id: 'length', label: 'Minimum 8 characters', test: (v: string) => v.length >= 8 },
  { id: 'upper', label: 'At least one uppercase letter', test: (v: string) => /[A-Z]/.test(v) },
  { id: 'lower', label: 'At least one lowercase letter', test: (v: string) => /[a-z]/.test(v) },
  { id: 'digit', label: 'At least one digit', test: (v: string) => /\d/.test(v) },
] as const

const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
const VALID_ROLES: ReadonlyArray<User['role']> = ['admin', 'engineer', 'reviewer', 'viewer']

/** Client-side pre-validation matching backend UserCreate schema rules. */
export function validateCreateUserInput(values: CreateUserFormValues): CreateUserFieldErrors {
  const errors: CreateUserFieldErrors = {}
  const trimmedName = values.full_name.trim()
  const trimmedEmail = values.email.trim()

  if (!trimmedName) {
    errors.full_name = 'Full name is required.'
  } else if (trimmedName.length < 2) {
    errors.full_name = 'Full name must be at least 2 characters.'
  }

  if (!trimmedEmail) {
    errors.email = 'Email address is required.'
  } else if (!EMAIL_PATTERN.test(trimmedEmail)) {
    errors.email = 'Enter a valid email address.'
  }

  if (!values.password) {
    errors.password = 'Password is required.'
  } else {
    const missing = PASSWORD_REQUIREMENTS.filter((req) => !req.test(values.password)).map((req) =>
      req.label.toLowerCase()
    )
    if (missing.length > 0) {
      errors.password = `Password must include: ${missing.join(', ')}.`
    }
  }

  if (!VALID_ROLES.includes(values.role)) {
    errors.role = 'Select a valid role.'
  }

  return errors
}

/** Map FastAPI/Axios error responses into safe plain-string field and form errors. */
export function parseCreateUserApiError(err: unknown): {
  fieldErrors: CreateUserFieldErrors
  formError: string | null
} {
  const fieldErrors: CreateUserFieldErrors = {}
  const anyErr = err as { response?: { status?: number; data?: { detail?: unknown } } }
  const status = anyErr?.response?.status
  const detail = anyErr?.response?.data?.detail

  if (Array.isArray(detail)) {
    const unmapped: string[] = []
    for (const item of detail) {
      const msg = getApiErrorMessage({ response: { data: { detail: [item] } } }, '')
      if (!msg) continue
      const loc = Array.isArray((item as { loc?: unknown })?.loc)
        ? ((item as { loc: unknown[] }).loc).map((part) => String(part).toLowerCase())
        : []

      if (loc.includes('password')) {
        fieldErrors.password = fieldErrors.password ? `${fieldErrors.password}; ${msg}` : msg
      } else if (loc.includes('email')) {
        fieldErrors.email = fieldErrors.email ? `${fieldErrors.email}; ${msg}` : msg
      } else if (loc.includes('full_name')) {
        fieldErrors.full_name = fieldErrors.full_name ? `${fieldErrors.full_name}; ${msg}` : msg
      } else if (loc.includes('role')) {
        fieldErrors.role = fieldErrors.role ? `${fieldErrors.role}; ${msg}` : msg
      } else {
        unmapped.push(msg)
      }
    }

    if (unmapped.length > 0) {
      return { fieldErrors, formError: unmapped.join('; ') }
    }
    if (Object.keys(fieldErrors).length > 0) {
      return { fieldErrors, formError: null }
    }
  }

  const safeMsg = getApiErrorMessage(err, 'Failed to create user.')
  const lower = safeMsg.toLowerCase()

  if (status === 409 || lower.includes('already registered') || lower.includes('email')) {
    fieldErrors.email = safeMsg
    return { fieldErrors, formError: null }
  }
  if (lower.includes('password')) {
    fieldErrors.password = safeMsg
    return { fieldErrors, formError: null }
  }
  if (lower.includes('full name') || lower.includes('full_name')) {
    fieldErrors.full_name = safeMsg
    return { fieldErrors, formError: null }
  }
  if (lower.includes('role') && lower.includes('invalid')) {
    fieldErrors.role = safeMsg
    return { fieldErrors, formError: null }
  }

  return { fieldErrors, formError: safeMsg }
}

/** Validate, submit, and safely normalize API errors while preserving input state on failure. */
export async function executeCreateUserSubmission(
  values: CreateUserFormValues,
  deps: {
    createUser: (payload: CreateUserFormValues) => Promise<User>
    refetchUsers?: () => Promise<unknown>
  }
): Promise<CreateUserSubmissionResult> {
  const clientErrors = validateCreateUserInput(values)
  if (Object.keys(clientErrors).length > 0) {
    return {
      ok: false,
      fieldErrors: clientErrors,
      formError: null,
      notice: null,
      resetFields: false,
    }
  }

  try {
    const created = await deps.createUser({
      email: values.email.trim(),
      full_name: values.full_name.trim(),
      password: values.password,
      role: values.role,
    })
    if (deps.refetchUsers) {
      try {
        await deps.refetchUsers()
      } catch {
        // User list query handles its own error banner; do not lose creation success state.
      }
    }
    return {
      ok: true,
      fieldErrors: {},
      formError: null,
      notice: `Created user ${created.email} with role "${created.role.toUpperCase()}".`,
      resetFields: true,
      createdUser: created,
    }
  } catch (err: unknown) {
    const parsed = parseCreateUserApiError(err)
    return {
      ok: false,
      fieldErrors: parsed.fieldErrors,
      formError: parsed.formError,
      notice: null,
      resetFields: false,
    }
  }
}

interface CreateTenantUserFormProps {
  values: CreateUserFormValues
  fieldErrors: CreateUserFieldErrors
  formError: string | null
  busy: boolean
  onChangeField: <K extends keyof CreateUserFormValues>(field: K, value: CreateUserFormValues[K]) => void
  onSubmit: (e: React.FormEvent) => void
}

export function CreateTenantUserForm({
  values,
  fieldErrors,
  formError,
  busy,
  onChangeField,
  onSubmit,
}: CreateTenantUserFormProps) {
  return (
    <form
      onSubmit={onSubmit}
      noValidate
      className="p-4 rounded-lg bg-gray-950 border border-gray-800 space-y-3 text-xs"
      data-testid="form-create-user"
    >
      <p className="font-semibold text-gray-300 flex items-center gap-1.5">
        <UserPlus className="w-3.5 h-3.5 text-indigo-400" /> Create Tenant User
      </p>

      {typeof formError === 'string' && formError && (
        <div
          className="p-2.5 rounded bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center gap-2"
          data-testid="create-user-form-error"
          role="alert"
        >
          <AlertTriangle className="w-4 h-4 flex-shrink-0" />
          <span>{formError}</span>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label htmlFor="new-user-name" className="block text-[11px] font-medium text-gray-400 mb-1">
            Full Name
          </label>
          <input
            id="new-user-name"
            type="text"
            placeholder="Full Name"
            value={values.full_name}
            onChange={(e) => onChangeField('full_name', e.target.value)}
            aria-invalid={Boolean(fieldErrors.full_name)}
            className={cn('input text-xs', fieldErrors.full_name && 'border-red-500/70 focus:border-red-500')}
            data-testid="input-new-user-name"
          />
          {typeof fieldErrors.full_name === 'string' && fieldErrors.full_name && (
            <p className="mt-1 text-[11px] text-red-400" data-testid="error-new-user-name" role="alert">
              {fieldErrors.full_name}
            </p>
          )}
        </div>

        <div>
          <label htmlFor="new-user-email" className="block text-[11px] font-medium text-gray-400 mb-1">
            Email Address
          </label>
          <input
            id="new-user-email"
            type="email"
            placeholder="user@atlas.local"
            value={values.email}
            onChange={(e) => onChangeField('email', e.target.value)}
            aria-invalid={Boolean(fieldErrors.email)}
            className={cn('input text-xs', fieldErrors.email && 'border-red-500/70 focus:border-red-500')}
            data-testid="input-new-user-email"
          />
          {typeof fieldErrors.email === 'string' && fieldErrors.email && (
            <p className="mt-1 text-[11px] text-red-400" data-testid="error-new-user-email" role="alert">
              {fieldErrors.email}
            </p>
          )}
        </div>

        <div>
          <label htmlFor="new-user-password" className="block text-[11px] font-medium text-gray-400 mb-1">
            Password
          </label>
          <input
            id="new-user-password"
            type="password"
            placeholder="Strong password"
            value={values.password}
            onChange={(e) => onChangeField('password', e.target.value)}
            aria-invalid={Boolean(fieldErrors.password)}
            className={cn('input text-xs', fieldErrors.password && 'border-red-500/70 focus:border-red-500')}
            data-testid="input-new-user-password"
          />
          {typeof fieldErrors.password === 'string' && fieldErrors.password && (
            <p className="mt-1 text-[11px] text-red-400" data-testid="error-new-user-password" role="alert">
              {fieldErrors.password}
            </p>
          )}
          <ul
            className="mt-2 space-y-1 text-[11px] text-gray-400"
            data-testid="password-requirements"
            aria-label="Password requirements"
          >
            {PASSWORD_REQUIREMENTS.map((req) => {
              const met = values.password.length > 0 && req.test(values.password)
              return (
                <li
                  key={req.id}
                  className={cn('flex items-center gap-1.5', met ? 'text-emerald-400' : 'text-gray-400')}
                >
                  <CheckCircle className={cn('w-3 h-3 flex-shrink-0', met ? 'text-emerald-400' : 'text-gray-600')} />
                  <span>{req.label}</span>
                </li>
              )
            })}
          </ul>
        </div>

        <div>
          <label htmlFor="new-user-role" className="block text-[11px] font-medium text-gray-400 mb-1">
            Role
          </label>
          <select
            id="new-user-role"
            value={values.role}
            onChange={(e) => onChangeField('role', e.target.value as User['role'])}
            aria-invalid={Boolean(fieldErrors.role)}
            className={cn('input text-xs', fieldErrors.role && 'border-red-500/70 focus:border-red-500')}
            data-testid="select-new-user-role"
          >
            <option value="engineer">Engineer</option>
            <option value="reviewer">Reviewer</option>
            <option value="viewer">Viewer</option>
            <option value="admin">Admin</option>
          </select>
          {typeof fieldErrors.role === 'string' && fieldErrors.role && (
            <p className="mt-1 text-[11px] text-red-400" data-testid="error-new-user-role" role="alert">
              {fieldErrors.role}
            </p>
          )}
        </div>
      </div>

      <div className="flex justify-end">
        <button type="submit" disabled={busy} className="btn-primary text-xs py-1.5 px-3" data-testid="btn-create-user">
          {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : 'Add User'}
        </button>
      </div>
    </form>
  )
}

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
  const [newRole, setNewRole] = useState<User['role']>('engineer')
  const [createFieldErrors, setCreateFieldErrors] = useState<CreateUserFieldErrors>({})
  const [createFormError, setCreateFormError] = useState<string | null>(null)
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
    } catch (err: unknown) {
      setSettingsError(getApiErrorMessage(err, 'Failed to update platform settings.'))
    } finally {
      setSavingSettings(false)
    }
  }

  const handleCreateFieldChange = <K extends keyof CreateUserFormValues>(
    field: K,
    value: CreateUserFormValues[K]
  ) => {
    if (field === 'full_name') setNewFullName(value)
    if (field === 'email') setNewEmail(value)
    if (field === 'password') setNewPassword(value)
    if (field === 'role') setNewRole(value as User['role'])
    setCreateFieldErrors((prev) => (prev[field] ? { ...prev, [field]: undefined } : prev))
    if (createFormError) setCreateFormError(null)
  }

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isAdmin || userBusy) return
    setUserBusy(true)
    setUserNotice(null)
    setUserError(null)
    setCreateFormError(null)
    setCreateFieldErrors({})
    try {
      const outcome = await executeCreateUserSubmission(
        {
          full_name: newFullName,
          email: newEmail,
          password: newPassword,
          role: newRole,
        },
        {
          createUser: usersApi.create,
          refetchUsers,
        }
      )
      if (outcome.ok) {
        setUserNotice(outcome.notice)
        if (outcome.resetFields) {
          setNewEmail('')
          setNewFullName('')
          setNewPassword('')
        }
      } else {
        setCreateFieldErrors(outcome.fieldErrors)
        setCreateFormError(outcome.formError)
      }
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
    } catch (err: unknown) {
      setUserError(getApiErrorMessage(err, 'Failed to update user.'))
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

          {typeof userNotice === 'string' && userNotice && (
            <div
              className="p-2.5 rounded bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-300 flex items-center gap-2"
              data-testid="create-user-success"
            >
              <CheckCircle className="w-4 h-4 flex-shrink-0" />
              {userNotice}
            </div>
          )}
          {typeof userError === 'string' && userError && (
            <div className="p-2.5 rounded bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 flex-shrink-0" />
              {userError}
            </div>
          )}

          {/* Create User Form */}
          <CreateTenantUserForm
            values={{
              full_name: newFullName,
              email: newEmail,
              password: newPassword,
              role: newRole,
            }}
            fieldErrors={createFieldErrors}
            formError={createFormError}
            busy={userBusy}
            onChangeField={handleCreateFieldChange}
            onSubmit={handleCreateUser}
          />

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
              Backend health check failed. Verify the ATLAS backend API is running and reachable.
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
