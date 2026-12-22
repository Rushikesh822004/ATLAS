import { useEffect, useState } from 'react'
import { useSearchParams, useNavigate } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ShieldCheck,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Clock,
  Lock,
  Loader2,
  ExternalLink,
  RefreshCw,
} from 'lucide-react'
import { changesApi, governanceApi } from '@/services/api'
import { ModuleGuide } from '@/components/common/ModuleGuide'
import { useAuthStore } from '@/app/store'
import { cn, formatDate, severityBadgeClass, getApiErrorMessage } from '@/utils'

export function GovernancePage() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { user } = useAuthStore()

  const initialChangeId = searchParams.get('changeId') || ''
  const [selectedChangeId, setSelectedChangeId] = useState<string>(initialChangeId)
  const [decision, setDecision] = useState<'approved' | 'rejected' | 'conditional'>('approved')
  const [comments, setComments] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [submitSuccess, setSubmitSuccess] = useState<string | null>(null)
  const [submitError, setSubmitError] = useState<string | null>(null)

  const {
    data: changes,
    isError: isErrorChanges,
    error: changesError,
    refetch: refetchChanges,
  } = useQuery({
    queryKey: ['changes'],
    queryFn: changesApi.list,
    retry: false,
  })

  useEffect(() => {
    if (!selectedChangeId && changes && changes.length > 0) {
      setSelectedChangeId(changes[0].id)
    }
  }, [changes, selectedChangeId])

  const {
    data: eligibility,
    isLoading: isLoadingEligibility,
    isError: isErrorEligibility,
    error: eligibilityError,
    refetch: refetchEligibility,
  } = useQuery({
    queryKey: ['governance-eligibility', selectedChangeId],
    queryFn: () => governanceApi.checkEligibility(selectedChangeId),
    enabled: !!selectedChangeId,
    retry: false,
  })

  const {
    data: approvalsData,
    isLoading: isLoadingApprovals,
    isError: isErrorApprovals,
    error: approvalsError,
    refetch: refetchApprovals,
  } = useQuery({
    queryKey: ['governance-approvals'],
    queryFn: () => governanceApi.listApprovals(),
    retry: false,
  })

  const {
    data: policyData,
    isError: isErrorPolicy,
    error: policyError,
    refetch: refetchPolicy,
  } = useQuery({
    queryKey: ['governance-policy'],
    queryFn: governanceApi.getPolicy,
    retry: false,
  })

  const canApprove = user?.role === 'admin' || user?.role === 'reviewer'

  const handleSubmitDecision = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!eligibility?.passport_id || isSubmitting) return

    setIsSubmitting(true)
    setSubmitSuccess(null)
    setSubmitError(null)
    try {
      const res = await governanceApi.submitApproval({
        passport_id: eligibility.passport_id,
        decision,
        comments: comments.trim() || undefined,
      })
      setSubmitSuccess(res.message)
      setComments('')
      await Promise.all([
        refetchEligibility(),
        refetchApprovals(),
        queryClient.invalidateQueries({ queryKey: ['changes'] }),
        queryClient.invalidateQueries({ queryKey: ['passports'] }),
        queryClient.invalidateQueries({ queryKey: ['change', selectedChangeId] }),
      ])
    } catch (err: any) {
      setSubmitError(err?.response?.data?.detail || err.message || 'Failed to record decision.')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-bold text-white flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-indigo-400" />
              Deployment Governance &amp; Approvals
            </h1>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
              Module 12
            </span>
          </div>
          <p className="text-xs text-gray-500 mt-1">
            Role-based human approval gates before deployment. ATLAS authorizes eligibility; it never executes terraform apply.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            refetchEligibility()
            refetchApprovals()
          }}
          className="btn-secondary text-xs flex items-center gap-1.5"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      <ModuleGuide
        moduleLabel="Module 12 · Deployment Governance"
        basis="live_db"
        what="Enforces role-based human sign-off rules: Low/Medium risk requires 1 reviewer, High/Critical risk requires 2 distinct reviewers."
        why="Prevents risky or unverified changes from being deployed without an issued Passport and accountable engineering sign-off."
        how="Select a Change Request below, review blocking reasons, submit Approved/Rejected/Conditional as an authorized role, and audit history."
      />

      {/* Active Authoritative Policy */}
      {isErrorPolicy ? (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center justify-between gap-2" data-testid="governance-policy-error">
          <span>Failed to load authoritative governance policy: {getApiErrorMessage(policyError, 'Policy unavailable.')}</span>
          <button type="button" onClick={() => refetchPolicy()} className="btn-secondary text-[11px] py-1 px-2.5">Retry</button>
        </div>
      ) : policyData && (
        <div className="p-3.5 rounded-lg bg-gray-900 border border-gray-800 text-xs flex flex-wrap items-center justify-between gap-2" data-testid="governance-policy-bar">
          <div className="flex flex-wrap items-center gap-3 text-gray-300">
            <span className="font-semibold text-indigo-300">Authoritative Policy:</span>
            <span className="font-mono text-[11px]">CRITICAL ≥ {policyData.risk_thresholds.critical}</span>
            <span className="font-mono text-[11px]">HIGH ≥ {policyData.risk_thresholds.high}</span>
            <span className="font-mono text-[11px]">MEDIUM ≥ {policyData.risk_thresholds.medium}</span>
            <span className="font-mono text-[11px]">Dual-Approval ≥ {policyData.dual_approval_min_risk_score}</span>
          </div>
          <span className="text-[11px] text-gray-500">Enforced by backend GovernanceEngine</span>
        </div>
      )}

      {/* Change Selector */}
      <div className="atlas-card p-5 space-y-3">
        <label className="block text-xs font-semibold text-gray-300">
          Select Change Assessment to Evaluate
        </label>
        <select
          value={selectedChangeId}
          onChange={(e) => {
            setSelectedChangeId(e.target.value)
            setSubmitError(null)
            setSubmitSuccess(null)
          }}
          className="input text-xs"
          data-testid="gov-change-select"
        >
          <option value="">-- Select a Change Request --</option>
          {changes?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.title} ({c.status.toUpperCase()})
            </option>
          ))}
        </select>
        {isErrorChanges && (
          <div className="p-2.5 rounded bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center justify-between gap-2" data-testid="gov-changes-error">
            <span>Failed to load change requests: {getApiErrorMessage(changesError, 'Changes query failed.')}</span>
            <button type="button" onClick={() => refetchChanges()} className="btn-secondary text-[11px] py-1 px-2.5">Retry</button>
          </div>
        )}
      </div>

      {/* Eligibility Evaluation */}
      {selectedChangeId && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="atlas-card p-5 lg:col-span-2 space-y-4" data-testid="governance-eligibility-card">
            <div className="flex items-center justify-between pb-3 border-b border-gray-800">
              <div>
                <h2 className="text-sm font-semibold text-white">Pre-Deployment Eligibility Gate</h2>
                <p className="text-xs text-gray-500 mt-0.5">Backend-enforced policy checklist</p>
              </div>
              {eligibility && (
                <span
                  className={cn(
                    'px-3 py-1 rounded-md text-xs font-mono font-bold',
                    eligibility.is_eligible
                      ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                      : 'bg-red-500/15 text-red-400 border border-red-500/30'
                  )}
                  data-testid="governance-decision-badge"
                >
                  {eligibility.decision}
                </span>
              )}
            </div>

            {isLoadingEligibility ? (
              <div className="skeleton h-32 rounded" />
            ) : isErrorEligibility ? (
              <div className="p-4 rounded-lg bg-red-500/10 border border-red-500/20 text-xs text-red-300 space-y-2" data-testid="governance-eligibility-error">
                <p>Failed to evaluate deployment eligibility: {getApiErrorMessage(eligibilityError, 'Eligibility check failed.')}</p>
                <button type="button" onClick={() => refetchEligibility()} className="btn-secondary text-[11px] py-1 px-2.5">Retry</button>
              </div>
            ) : eligibility ? (
              <div className="space-y-4 text-xs">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="p-3 rounded bg-gray-950 border border-gray-800">
                    <span className="text-gray-500 block text-[10px]">Risk Rating</span>
                    <span className={cn('mt-1 inline-block', severityBadgeClass(eligibility.risk_level as any))}>
                      {eligibility.risk_level.toUpperCase()} ({Math.round(eligibility.risk_score)})
                    </span>
                  </div>
                  <div className="p-3 rounded bg-gray-950 border border-gray-800">
                    <span className="text-gray-500 block text-[10px]">Approvals</span>
                    <span className="text-sm font-bold text-white mt-1 block">
                      {eligibility.approvals_received} / {eligibility.approvals_required}
                    </span>
                  </div>
                  <div className="p-3 rounded bg-gray-950 border border-gray-800">
                    <span className="text-gray-500 block text-[10px]">Passport</span>
                    <span className="font-mono text-indigo-300 mt-1 block truncate">
                      {eligibility.passport_number || 'NOT ISSUED'}
                    </span>
                  </div>
                  <div className="p-3 rounded bg-gray-950 border border-gray-800">
                    <span className="text-gray-500 block text-[10px]">Passport State</span>
                    <span className="font-mono uppercase text-gray-200 mt-1 block">
                      {eligibility.passport_status || 'NONE'}
                    </span>
                  </div>
                </div>

                {eligibility.blocking_reasons.length > 0 ? (
                  <div className="p-3.5 rounded-lg bg-red-950/30 border border-red-800/40 space-y-1.5">
                    <span className="font-semibold text-red-300 flex items-center gap-1.5">
                      <XCircle className="w-4 h-4 text-red-400" />
                      Blocking Policy Requirements ({eligibility.blocking_reasons.length})
                    </span>
                    <ul className="list-disc list-inside text-red-200/90 space-y-1">
                      {eligibility.blocking_reasons.map((r, idx) => (
                        <li key={idx}>{r}</li>
                      ))}
                    </ul>
                  </div>
                ) : (
                  <div className="p-3.5 rounded-lg bg-emerald-950/30 border border-emerald-800/40 flex items-center gap-2 text-emerald-300">
                    <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                    <span>All ATLAS governance gates satisfied. Change is authorized for human-supervised rollout.</span>
                  </div>
                )}

                {eligibility.warnings.length > 0 && (
                  <div className="p-3 rounded-lg bg-amber-950/30 border border-amber-800/40 text-amber-200 space-y-1">
                    <span className="font-semibold flex items-center gap-1.5">
                      <AlertTriangle className="w-3.5 h-3.5 text-amber-400" /> Warnings
                    </span>
                    {eligibility.warnings.map((w, idx) => (
                      <p key={idx}>{w}</p>
                    ))}
                  </div>
                )}

                <div className="pt-1 flex gap-2">
                  <button
                    type="button"
                    onClick={() => navigate(`/changes/${eligibility.change_id}`)}
                    className="btn-secondary text-xs flex items-center gap-1.5"
                  >
                    <ExternalLink className="w-3.5 h-3.5" /> Inspect Full Change Detail
                  </button>
                </div>
              </div>
            ) : null}
          </div>

          {/* Reviewer Decision Form */}
          <div className="atlas-card p-5 space-y-4">
            <h2 className="text-sm font-semibold text-white">Submit Review Decision</h2>

            {!canApprove ? (
              <div
                className="p-3.5 rounded-lg bg-amber-950/30 border border-amber-800/40 text-xs text-amber-300 flex items-start gap-2"
                data-testid="governance-role-restricted"
              >
                <Lock className="w-4 h-4 flex-shrink-0 mt-0.5" />
                <span>
                  Your role (<strong className="uppercase">{user?.role || 'viewer'}</strong>) can submit changes and check readiness gates,
                  but cannot approve/reject governance requests or approve your own changes. Decisions require an{' '}
                  <strong>Admin</strong> or <strong>Reviewer</strong>.
                </span>
              </div>
            ) : !eligibility?.passport_id ? (
              <div className="p-3.5 rounded-lg bg-gray-900 border border-gray-800 text-xs text-gray-400 space-y-2">
                <p>Generate a Cloud Consequence Passport on the Change Detail page before recording an approval decision.</p>
                <button
                  type="button"
                  onClick={() => navigate(`/changes/${selectedChangeId}`)}
                  className="btn-primary text-xs w-full justify-center"
                >
                  Go to Change Detail
                </button>
              </div>
            ) : (
              <form onSubmit={handleSubmitDecision} className="space-y-3 text-xs">
                <div>
                  <label className="block text-gray-400 mb-1">Decision</label>
                  <select
                    value={decision}
                    onChange={(e) => setDecision(e.target.value as any)}
                    className="input text-xs"
                    data-testid="select-governance-decision"
                  >
                    <option value="approved">Approve Deployment Readiness</option>
                    <option value="conditional">Conditional Approval</option>
                    <option value="rejected">Reject Change</option>
                  </select>
                </div>

                <div>
                  <label className="block text-gray-400 mb-1">Reviewer Justification / Comments</label>
                  <textarea
                    value={comments}
                    onChange={(e) => setComments(e.target.value)}
                    rows={3}
                    className="input text-xs"
                    placeholder="Document maintenance window, snapshot verification, or rejection rationale..."
                    data-testid="input-governance-comments"
                  />
                </div>

                {eligibility.approvals_required >= 2 && (
                  <p className="text-[11px] text-amber-300/90 leading-relaxed">
                    Dual-approval policy active: high/critical changes require 2 separate authorized reviewers (e.g., Admin + Reviewer) to sign off.
                  </p>
                )}

                {submitSuccess && (
                  <div className="p-2.5 rounded bg-emerald-500/10 border border-emerald-500/20 text-emerald-300" data-testid="governance-submit-success">
                    {submitSuccess}
                  </div>
                )}

                {submitError && (
                  <div className="p-2.5 rounded bg-red-500/10 border border-red-500/20 text-red-300" data-testid="governance-submit-error">
                    {submitError}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={isSubmitting || eligibility.passport_status === 'approved' || eligibility.passport_status === 'rejected'}
                  className="btn-primary w-full justify-center text-xs py-2"
                  data-testid="btn-submit-governance"
                >
                  {isSubmitting ? <><Loader2 className="w-3.5 h-3.5 animate-spin" /> Recording...</> : 'Record Signed Decision'}
                </button>
              </form>
            )}
          </div>
        </div>
      )}

      {/* Historical Approval Audit Trail */}
      <div className="atlas-card p-5 space-y-3" data-testid="governance-audit-history">
        <h2 className="text-sm font-semibold text-white">Governance Approval Audit Trail</h2>
        {isLoadingApprovals ? (
          <div className="skeleton h-20 rounded" />
        ) : isErrorApprovals ? (
          <div className="p-4 rounded-lg bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center justify-between gap-2" data-testid="governance-approvals-error">
            <span>Failed to load governance approval audit trail: {getApiErrorMessage(approvalsError, 'Audit history unavailable.')}</span>
            <button type="button" onClick={() => refetchApprovals()} className="btn-secondary text-[11px] py-1 px-2.5">Retry</button>
          </div>
        ) : !approvalsData?.approvals?.length ? (
          <p className="text-xs text-gray-500 py-4 text-center">No reviewer approval decisions recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-[11px] uppercase text-gray-500 border-b border-gray-800">
                <tr>
                  <th className="py-2 px-3">Passport</th>
                  <th className="py-2 px-3">Reviewer</th>
                  <th className="py-2 px-3">Decision</th>
                  <th className="py-2 px-3">Comments</th>
                  <th className="py-2 px-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800/60">
                {approvalsData.approvals.map((rec) => (
                  <tr key={rec.id}>
                    <td className="py-2.5 px-3 font-mono text-indigo-300">{rec.passport_number || rec.passport_id.slice(0, 8)}</td>
                    <td className="py-2.5 px-3 text-gray-200">
                      {rec.reviewer_name}
                      {rec.reviewer_role && <span className="ml-1.5 text-[10px] text-gray-500 uppercase">({rec.reviewer_role})</span>}
                    </td>
                    <td className="py-2.5 px-3">
                      <span className={cn('text-[10px] font-mono px-2 py-0.5 rounded uppercase font-semibold', {
                        'bg-emerald-500/15 text-emerald-400': rec.decision === 'approved',
                        'bg-red-500/15 text-red-400': rec.decision === 'rejected',
                        'bg-amber-500/15 text-amber-400': rec.decision === 'conditional',
                      })}>
                        {rec.decision}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-gray-400">{rec.comments || '—'}</td>
                    <td className="py-2.5 px-3 text-gray-500 flex items-center gap-1">
                      <Clock className="w-3 h-3" /> {formatDate(rec.decided_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}

