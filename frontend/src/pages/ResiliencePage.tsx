import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  AlertTriangle,
  CheckSquare,
  Clock,
  ShieldCheck,
  RefreshCw,
  Loader2,
  CheckCircle2,
  ShieldAlert,
  X,
  FileText,
  AlertCircle,
} from 'lucide-react'
import { changesApi, resilienceApi } from '@/services/api'
import { useAuthStore } from '@/app/store'
import { ModuleGuide } from '@/components/common/ModuleGuide'
import { severityBadgeClass, timeAgo, cn } from '@/utils'
import type { DebtStatus, ResilienceDebtItem } from '@/types'

interface ConfirmModalState {
  item: ResilienceDebtItem
  targetStatus: DebtStatus
  title: string
  confirmButtonText: string
  confirmButtonClass: string
}

export function ResiliencePage() {
  const { user } = useAuthStore()
  const canAcceptRisk = user?.role === 'admin' || user?.role === 'reviewer'
  const [confirmModal, setConfirmModal] = useState<ConfirmModalState | null>(null)
  const [resolutionNotes, setResolutionNotes] = useState('')
  const [updatingId, setUpdatingId] = useState<string | null>(null)
  const [apiError, setApiError] = useState<string | null>(null)
  const [successMessage, setSuccessMessage] = useState<string | null>(null)
  const [selectedChangeId, setSelectedChangeId] = useState<string>('all')
  const [selectedStatus, setSelectedStatus] = useState<string>('all')

  const { data: changes } = useQuery({
    queryKey: ['changes'],
    queryFn: changesApi.list,
  })

  const {
    data: debtItems,
    isLoading,
    isError: isListError,
    error: listError,
    refetch,
  } = useQuery({
    queryKey: ['resilience-debt', selectedChangeId, selectedStatus],
    queryFn: () => resilienceApi.listDebt(selectedChangeId, selectedStatus),
    retry: false,
  })

  // ── Execute Status Update ──────────────────────────────────────────────
  const handleUpdateStatus = async (
    debtId: string,
    status: DebtStatus,
    notes?: string
  ) => {
    setUpdatingId(debtId)
    setApiError(null)
    setSuccessMessage(null)

    try {
      await resilienceApi.updateStatus(debtId, status, notes || undefined)
      setSuccessMessage(
        `Debt item status updated to "${status.toUpperCase().replace('_', ' ')}"`
      )
      setConfirmModal(null)
      setResolutionNotes('')
      await refetch()
    } catch (err: any) {
      const msg =
        err?.response?.data?.detail || err?.message || 'Failed to update resilience debt status'
      setApiError(msg)
    } finally {
      setUpdatingId(null)
    }
  }

  // ── Open Modal for Confirmations ───────────────────────────────────────
  const openConfirmModal = (item: ResilienceDebtItem, targetStatus: DebtStatus) => {
    setResolutionNotes('')
    setApiError(null)

    if (targetStatus === 'resolved') {
      setConfirmModal({
        item,
        targetStatus: 'resolved',
        title: 'Confirm Debt Resolution',
        confirmButtonText: 'Mark Resolved',
        confirmButtonClass: 'bg-emerald-600 hover:bg-emerald-500 text-white',
      })
    } else if (targetStatus === 'accepted') {
      setConfirmModal({
        item,
        targetStatus: 'accepted',
        title: 'Confirm Risk Acceptance',
        confirmButtonText: 'Accept Risk',
        confirmButtonClass: 'bg-purple-600 hover:bg-purple-500 text-white',
      })
    }
  }

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-amber-400" />
            Resilience Debt Ledger
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Catalog of unaddressed reliability risks, missing health checks, SPOFs, and untested recovery procedures.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedChangeId}
            onChange={(e) => setSelectedChangeId(e.target.value)}
            className="input text-xs py-1.5 w-full sm:w-auto max-w-full"
            data-testid="debt-change-filter"
          >
            <option value="all">All Changes</option>
            {changes?.map((c) => (
              <option key={c.id} value={c.id}>{c.title}</option>
            ))}
          </select>
          <select
            value={selectedStatus}
            onChange={(e) => setSelectedStatus(e.target.value)}
            className="input text-xs py-1.5 w-auto"
            data-testid="debt-status-filter"
          >
            <option value="all">All Statuses</option>
            <option value="open">Open</option>
            <option value="in_progress">In Progress</option>
            <option value="resolved">Resolved</option>
            <option value="accepted">Accepted Risk</option>
          </select>
          <button
            onClick={() => refetch()}
            className="btn-secondary text-xs py-1.5 px-3 flex items-center gap-1.5"
            id="btn-refresh-debt"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      {/* Governance & Ledger Disclosure (Requirement 7) */}
      <ModuleGuide
        moduleLabel="Module 07 · Resilience Debt Ledger"
        basis="live_db"
        what="Tracks unresolved architectural weaknesses such as Single Points of Failure and missing backup/failover controls."
        why="Making reliability risks trackable prevents teams from forgetting high-risk infrastructure shortcuts after deployment."
        how="Filter by Change Request or status, start remediation, mark items Resolved with notes, or record Accepted Risk rationale."
      />

      <div className="atlas-card p-4 border-amber-500/20 bg-amber-500/5 flex items-start gap-3">
        <AlertTriangle className="w-5 h-5 text-amber-400 flex-shrink-0 mt-0.5" />
        <div className="text-xs text-amber-200/90 leading-relaxed">
          <span className="font-semibold text-amber-300">Governance & Ledger Tracking Disclosure:</span>{' '}
          Status changes record architectural remediation progress, verification notes, or accepted risks in the
          ATLAS governance database. This <strong className="text-amber-300">does NOT execute live infrastructure alterations or remediate actual AWS resources</strong>.
        </div>
      </div>

      {/* Notifications */}
      {apiError && (
        <div
          className="p-3.5 rounded-lg bg-red-950/40 border border-red-800 text-red-300 text-xs flex items-center justify-between"
          data-testid="debt-api-error"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-red-400 flex-shrink-0" />
            <span>{apiError}</span>
          </div>
          <button onClick={() => setApiError(null)} className="text-red-400 hover:text-red-200">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {successMessage && (
        <div
          className="p-3.5 rounded-lg bg-emerald-950/40 border border-emerald-800 text-emerald-300 text-xs flex items-center justify-between"
          data-testid="debt-success-message"
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-400 flex-shrink-0" />
            <span>{successMessage}</span>
          </div>
          <button onClick={() => setSuccessMessage(null)} className="text-emerald-400 hover:text-emerald-200">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Debt Ledger Items */}
      <div className="atlas-card p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
            <FileText className="w-4 h-4 text-indigo-400" />
            Recorded Resilience Debt Items
            {debtItems && debtItems.length > 0 && (
              <span className="text-xs font-normal text-gray-500 font-mono">
                ({debtItems.length} {debtItems.length === 1 ? 'item' : 'items'})
              </span>
            )}
          </h2>
        </div>

        {isLoading ? (
          <div className="space-y-3">
            {[...Array(3)].map((_, i) => (
              <div key={i} className="skeleton h-16 w-full rounded" />
            ))}
          </div>
        ) : isListError ? (
          <div className="text-center py-8 space-y-2 text-xs" data-testid="debt-list-error">
            <AlertTriangle className="w-7 h-7 text-red-400 mx-auto" />
            <p className="text-red-300 font-medium">Failed to load Resilience Debt items</p>
            <p className="text-gray-500">{(listError as Error)?.message || 'Backend API unavailable.'}</p>
            <button type="button" onClick={() => refetch()} className="btn-secondary text-xs mx-auto">
              Retry
            </button>
          </div>
        ) : !debtItems || debtItems.length === 0 ? (
          <div className="text-center py-8 text-gray-500 text-xs" data-testid="empty-debt-notice">
            <ShieldCheck className="w-8 h-8 mx-auto mb-2 text-emerald-500" />
            <p className="text-gray-300 font-medium">No Resilience Debt Logged</p>
            <p className="text-gray-500 mt-0.5">All monitored resources meet redundancy and backup requirements.</p>
          </div>
        ) : (
          <div className="divide-y divide-gray-800" data-testid="debt-items-list">
            {debtItems.map((item: ResilienceDebtItem) => {
              const isUpdating = updatingId === item.id
              const notes = (item.evidence as Record<string, any>)?.resolution_notes
              const updatedBy = (item.evidence as Record<string, any>)?.updated_by

              return (
                <div
                  key={item.id}
                  className="py-4 flex flex-col md:flex-row md:items-center justify-between gap-4 text-xs hover:bg-gray-900/30 px-3 rounded transition-colors"
                  data-testid={`debt-item-${item.id}`}
                >
                  <div className="space-y-1.5 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className={severityBadgeClass(item.severity)}>{item.severity.toUpperCase()}</span>
                      <span className="font-semibold text-gray-200 text-sm">{item.title}</span>
                      <span
                        className={cn(
                          'px-2 py-0.5 rounded text-[10px] font-bold uppercase font-mono tracking-wide',
                          item.status === 'open'
                            ? 'bg-amber-950/60 text-amber-400 border border-amber-800/40'
                            : item.status === 'in_progress'
                            ? 'bg-blue-950/60 text-blue-400 border border-blue-800/40'
                            : item.status === 'resolved'
                            ? 'bg-emerald-950/60 text-emerald-400 border border-emerald-800/40'
                            : 'bg-purple-950/60 text-purple-400 border border-purple-800/40'
                        )}
                        data-testid={`status-badge-${item.id}`}
                      >
                        {item.status.replace('_', ' ')}
                      </span>
                    </div>

                    {item.description && (
                      <p className="text-gray-400 text-xs leading-relaxed">{item.description}</p>
                    )}

                    {item.suggested_remediation && (
                      <p className="text-indigo-300/80 text-[11px] font-mono">
                        Remediation hint: {item.suggested_remediation}
                      </p>
                    )}

                    {notes && (
                      <div className="mt-1 p-2 rounded bg-gray-900 border border-gray-800 text-[11px] text-gray-300">
                        <span className="text-gray-500 font-semibold">Resolution Notes: </span>
                        {notes}
                        {updatedBy && <span className="text-gray-500"> ({updatedBy})</span>}
                      </div>
                    )}

                    <div className="flex items-center gap-3 text-gray-500 text-[11px] pt-1">
                      <span className="flex items-center gap-1">
                        <Clock className="w-3 h-3 text-gray-600" />
                        Logged {timeAgo(item.created_at)}
                      </span>
                      {item.status === 'resolved' && item.resolved_at && (
                        <span className="text-emerald-500" data-testid={`timestamp-resolved-${item.id}`}>
                          • Resolved {timeAgo(item.resolved_at)}
                        </span>
                      )}
                      {item.status === 'accepted' && item.accepted_at && (
                        <span className="text-purple-400" data-testid={`timestamp-accepted-${item.id}`}>
                          • Accepted {timeAgo(item.accepted_at)}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Status Actions (Requirement 2) */}
                  <div className="flex items-center gap-2 flex-wrap flex-shrink-0 self-start md:self-center">
                    {/* Action 1: Start Remediation (in_progress) */}
                    {item.status === 'open' && (
                      <button
                        type="button"
                        disabled={isUpdating}
                        onClick={() => handleUpdateStatus(item.id, 'in_progress')}
                        className="btn-secondary py-1 px-2.5 text-xs text-blue-300 hover:text-white flex items-center gap-1.5"
                        data-testid={`btn-start-remediation-${item.id}`}
                        title="Transition status to In Progress"
                      >
                        {isUpdating ? (
                          <Loader2 className="w-3 h-3 animate-spin text-blue-400" />
                        ) : (
                          <CheckSquare className="w-3 h-3 text-blue-400" />
                        )}
                        Start Remediation
                      </button>
                    )}

                    {/* Action 2: Mark Resolved (resolved) */}
                    {item.status !== 'resolved' && (
                      <button
                        type="button"
                        disabled={isUpdating}
                        onClick={() => openConfirmModal(item, 'resolved')}
                        className="btn-secondary py-1 px-2.5 text-xs text-emerald-300 hover:text-white flex items-center gap-1.5"
                        data-testid={`btn-mark-resolved-${item.id}`}
                        title="Mark debt as resolved"
                      >
                        <CheckCircle2 className="w-3 h-3 text-emerald-400" />
                        Mark Resolved
                      </button>
                    )}

                    {/* Action 3: Accept Risk (accepted — Admin / Reviewer only) */}
                    {canAcceptRisk && item.status !== 'accepted' && (
                      <button
                        type="button"
                        disabled={isUpdating}
                        onClick={() => openConfirmModal(item, 'accepted')}
                        className="btn-secondary py-1 px-2.5 text-xs text-purple-300 hover:text-white flex items-center gap-1.5"
                        data-testid={`btn-accept-risk-${item.id}`}
                        title="Formally accept risk without changes"
                      >
                        <ShieldAlert className="w-3 h-3 text-purple-400" />
                        Accept Risk
                      </button>
                    )}

                    {/* Action 4: Reopen if resolved or accepted */}
                    {(item.status === 'resolved' || item.status === 'accepted') && (
                      <button
                        type="button"
                        disabled={isUpdating}
                        onClick={() => handleUpdateStatus(item.id, 'open')}
                        className="btn-secondary py-1 px-2.5 text-xs text-amber-300 hover:text-white flex items-center gap-1.5"
                        data-testid={`btn-reopen-${item.id}`}
                        title="Reopen resilience debt item"
                      >
                        {isUpdating ? (
                          <Loader2 className="w-3 h-3 animate-spin text-amber-400" />
                        ) : (
                          <RefreshCw className="w-3 h-3 text-amber-400" />
                        )}
                        Reopen
                      </button>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* Confirmation & Resolution Notes Modal (Requirements 3 & 4) */}
      {confirmModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4"
          data-testid="debt-confirm-modal"
        >
          <div className="bg-gray-950 border border-gray-800 rounded-xl p-5 max-w-md w-full space-y-4 shadow-xl">
            <div className="flex items-center justify-between border-b border-gray-800 pb-3">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-400" />
                {confirmModal.title}
              </h3>
              <button
                onClick={() => setConfirmModal(null)}
                className="text-gray-400 hover:text-gray-200"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-2 text-xs text-gray-300">
              <p>
                You are updating the status for:
              </p>
              <div className="p-2.5 rounded bg-gray-900 border border-gray-800 text-gray-200 font-medium">
                {confirmModal.item.title}
              </div>
              <p className="text-gray-400 text-[11px] leading-relaxed">
                Target Status:{' '}
                <strong className="text-white uppercase font-mono">
                  {confirmModal.targetStatus}
                </strong>
                . This records governance status in the ATLAS ledger and does not alter live infrastructure.
              </p>
            </div>

            {/* Optional Resolution Notes (Requirement 3) */}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-gray-300 block">
                Optional Resolution Notes / Rationale:
              </label>
              <textarea
                value={resolutionNotes}
                onChange={(e) => setResolutionNotes(e.target.value)}
                placeholder="e.g., Automated snapshot schedule configured in Terraform module db_backup."
                rows={3}
                className="w-full bg-gray-900 border border-gray-800 rounded-lg p-2.5 text-xs text-gray-200 focus:outline-none focus:border-indigo-500 placeholder-gray-600"
                data-testid="input-resolution-notes"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-gray-800">
              <button
                type="button"
                onClick={() => setConfirmModal(null)}
                className="btn-secondary text-xs py-1.5 px-3"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={updatingId !== null}
                onClick={() =>
                  handleUpdateStatus(
                    confirmModal.item.id,
                    confirmModal.targetStatus,
                    resolutionNotes
                  )
                }
                className={cn('text-xs py-1.5 px-3.5 rounded font-medium flex items-center gap-1.5 transition-colors', confirmModal.confirmButtonClass)}
                data-testid="btn-confirm-status-update"
              >
                {updatingId !== null && <Loader2 className="w-3 h-3 animate-spin" />}
                {confirmModal.confirmButtonText}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
