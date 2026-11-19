import { useParams, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowLeft, AlertTriangle, ShieldAlert, Server,
  GitBranch, CheckCircle, XCircle, Clock, Info, Network
} from 'lucide-react'
import { changesApi } from '@/services/api'
import { DependencyGraphView } from '@/components/graph/DependencyGraphView'
import { cn, timeAgo, changeStatusConfig, severityBadgeClass, formatDate } from '@/utils'
import type { RiskFinding, Severity } from '@/types'

function RiskFindingCard({ finding }: { finding: RiskFinding }) {
  return (
    <div className="atlas-card p-4">
      <div className="flex items-start gap-3">
        <AlertTriangle className={cn('w-4 h-4 flex-shrink-0 mt-0.5', {
          'text-red-400': finding.severity === 'critical',
          'text-orange-400': finding.severity === 'high',
          'text-yellow-400': finding.severity === 'medium',
          'text-blue-400': finding.severity === 'low',
          'text-gray-400': finding.severity === 'info',
        })} />
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-1">
            <span className={severityBadgeClass(finding.severity)}>{finding.severity.toUpperCase()}</span>
            <span className="text-xs text-gray-500">{finding.category}</span>
            <span className="text-xs text-gray-600">Confidence: {Math.round(finding.confidence * 100)}%</span>
          </div>
          <h4 className="text-sm font-medium text-gray-200">{finding.title}</h4>
          <p className="text-xs text-gray-500 mt-1">{finding.description}</p>
          {finding.affected_resources.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1">
              {finding.affected_resources.map((r, i) => (
                <span key={i} className="text-[10px] font-mono px-1.5 py-0.5 bg-gray-800 border border-gray-700 rounded text-gray-400">
                  {r}
                </span>
              ))}
            </div>
          )}
          <div className="mt-2 p-2 rounded bg-indigo-500/5 border border-indigo-500/10">
            <p className="text-xs text-indigo-300/80">
              <span className="font-medium text-indigo-400">Recommended: </span>
              {finding.recommended_action}
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}

export function ChangeDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()

  const { data: change, isLoading, error } = useQuery({
    queryKey: ['change', id],
    queryFn: () => changesApi.get(id!),
    enabled: !!id,
  })

  if (isLoading) {
    return (
      <div className="p-6 max-w-7xl mx-auto">
        <div className="skeleton h-5 w-48 rounded mb-6" />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="atlas-card p-5 lg:col-span-2">
            <div className="skeleton h-4 w-32 mb-4 rounded" />
            {[...Array(3)].map((_, i) => <div key={i} className="skeleton h-20 rounded mb-2" />)}
          </div>
        </div>
      </div>
    )
  }

  if (error || !change) {
    return (
      <div className="p-6 max-w-7xl mx-auto">
        <div className="atlas-card p-8 flex flex-col items-center text-center">
          <XCircle className="w-8 h-8 text-red-500 mb-3" />
          <h3 className="text-base font-semibold text-gray-300 mb-2">Change not found</h3>
          <button onClick={() => navigate('/changes')} className="btn-secondary mt-4">
            <ArrowLeft className="w-4 h-4" /> Back to Changes
          </button>
        </div>
      </div>
    )
  }

  const statusCfg = changeStatusConfig(change.status)
  const assessment = change.assessment
  const summary = change.parsed_changes?.summary

  return (
    <div className="p-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex items-center gap-3 mb-6">
        <button onClick={() => navigate('/changes')} className="p-1.5 rounded-lg hover:bg-gray-800 text-gray-500 hover:text-gray-300">
          <ArrowLeft className="w-4 h-4" />
        </button>
        <div className="flex-1">
          <h1 className="text-xl font-bold text-white">{change.title}</h1>
          <div className="flex items-center gap-3 mt-1">
            <span className={cn('text-xs px-2 py-0.5 rounded-md font-medium', statusCfg.color, statusCfg.bg)}>
              {statusCfg.label}
            </span>
            <span className="text-xs text-gray-500">Submitted {timeAgo(change.created_at)}</span>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Main content */}
        <div className="lg:col-span-2 space-y-4">
          {/* Plan Summary */}
          {summary && (
            <div className="atlas-card p-5">
              <h2 className="text-sm font-semibold text-gray-200 mb-4">Plan Summary</h2>
              <div className="grid grid-cols-3 gap-4">
                {[
                  { label: 'Total Resources', value: summary.total_resources },
                  { label: 'Total Changes', value: summary.total_changes },
                  { label: 'Destructive Changes', value: summary.destructive_changes, danger: true },
                ].map(({ label, value, danger }) => (
                  <div key={label} className="text-center">
                    <div className={cn('text-2xl font-bold', danger && value > 0 ? 'text-red-400' : 'text-white')}>
                      {value}
                    </div>
                    <div className="text-xs text-gray-500 mt-0.5">{label}</div>
                  </div>
                ))}
              </div>

              {/* Action breakdown */}
              {summary.by_action && Object.keys(summary.by_action).length > 0 && (
                <div className="mt-4 pt-4 border-t border-gray-800">
                  <p className="text-xs text-gray-500 mb-2">Changes by Action</p>
                  <div className="flex flex-wrap gap-2">
                    {Object.entries(summary.by_action).map(([action, count]) => (
                      <span key={action} className={cn('text-xs px-2 py-0.5 rounded-md font-medium', {
                        'bg-red-500/10 text-red-400': action === 'delete',
                        'bg-orange-500/10 text-orange-400': action === 'replace',
                        'bg-emerald-500/10 text-emerald-400': action === 'create',
                        'bg-blue-500/10 text-blue-400': action === 'update',
                        'bg-gray-500/10 text-gray-400': action === 'no-op',
                      })}>
                        {action}: {count}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Interactive Dependency Graph & Blast Radius */}
          {assessment?.dependency_graph && (
            <div className="atlas-card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
                  <Network className="w-4 h-4 text-indigo-400" />
                  Infrastructure Dependency Topology & Blast Radius
                </h2>
                <span className="text-[11px] text-gray-500">React Flow Interactive Engine</span>
              </div>
              <DependencyGraphView
                topology={assessment.dependency_graph as any}
                highlightedBlastRadius={Object.keys(assessment.blast_radius || {})}
              />
            </div>
          )}

          {/* Risk Findings */}
          {assessment && (
            <div className="atlas-card p-5">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-sm font-semibold text-gray-200">Risk Findings</h2>
                <div className="flex items-center gap-2">
                  <span className={cn('text-xs px-2 py-0.5 rounded-md font-medium', {
                    'bg-red-500/10 text-red-400': assessment.risk_level === 'critical',
                    'bg-orange-500/10 text-orange-400': assessment.risk_level === 'high',
                    'bg-yellow-500/10 text-yellow-400': assessment.risk_level === 'medium',
                    'bg-blue-500/10 text-blue-400': assessment.risk_level === 'low',
                    'bg-gray-500/10 text-gray-400': assessment.risk_level === 'info',
                  })}>
                    {assessment.risk_level.toUpperCase()} RISK
                  </span>
                  <span className="text-xs text-gray-500">Score: {Math.round(assessment.risk_score)}</span>
                </div>
              </div>

              {assessment.risk_findings.length === 0 ? (
                <div className="flex items-center gap-2 p-3 rounded-lg bg-emerald-500/5 border border-emerald-500/10">
                  <CheckCircle className="w-4 h-4 text-emerald-400 flex-shrink-0" />
                  <p className="text-xs text-emerald-300">No risk findings detected for this change.</p>
                </div>
              ) : (
                <div className="space-y-3">
                  {assessment.risk_findings.map((finding) => (
                    <RiskFindingCard key={finding.id} finding={finding} />
                  ))}
                </div>
              )}

              {/* Analysis note */}
              <div className="mt-3 flex items-start gap-2 p-2 rounded bg-gray-800/50">
                <Info className="w-3 h-3 text-gray-600 flex-shrink-0 mt-0.5" />
                <p className="text-[10px] text-gray-600">{assessment.summary?.analysis_note}</p>
              </div>
            </div>
          )}

          {change.status === 'failed' && (
            <div className="atlas-card p-4 border-red-500/20">
              <div className="flex items-center gap-2 text-red-400 mb-2">
                <XCircle className="w-4 h-4" />
                <span className="text-sm font-medium">Analysis Failed</span>
              </div>
              <p className="text-xs text-gray-500">The analysis encountered an error. Check backend logs for details.</p>
            </div>
          )}
        </div>

        {/* Sidebar */}
        <div className="space-y-4">
          {/* Risk Score Card */}
          {assessment && (
            <div className="atlas-card p-5">
              <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-3">Risk Score</h3>
              <div className="text-center">
                <div className={cn('text-4xl font-bold mb-1', {
                  'text-red-400': assessment.risk_level === 'critical',
                  'text-orange-400': assessment.risk_level === 'high',
                  'text-yellow-400': assessment.risk_level === 'medium',
                  'text-blue-400': assessment.risk_level === 'low',
                  'text-gray-400': assessment.risk_level === 'info',
                })}>
                  {Math.round(assessment.risk_score)}
                </div>
                <div className="text-xs text-gray-500">/ 100 — {assessment.risk_level.toUpperCase()}</div>
              </div>

              <div className="mt-4 space-y-1">
                {Object.entries(assessment.summary?.finding_counts || {}).map(([severity, count]) => (
                  count > 0 && (
                    <div key={severity} className="flex items-center justify-between text-xs">
                      <span className="text-gray-500 capitalize">{severity}</span>
                      <span className={cn({
                        'text-red-400': severity === 'critical',
                        'text-orange-400': severity === 'high',
                        'text-yellow-400': severity === 'medium',
                        'text-blue-400': severity === 'low',
                        'text-gray-400': severity === 'info',
                      })}>{count}</span>
                    </div>
                  )
                ))}
              </div>
            </div>
          )}

          {/* Change Metadata */}
          <div className="atlas-card p-5">
            <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-3">Metadata</h3>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-gray-500">Status</span>
                <span className={statusCfg.color}>{statusCfg.label}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-500">Created</span>
                <span className="text-gray-400">{formatDate(change.created_at)}</span>
              </div>
              {change.parsed_changes?.terraform_version && (
                <div className="flex justify-between">
                  <span className="text-gray-500">Terraform</span>
                  <span className="text-gray-400 font-mono">v{change.parsed_changes.terraform_version}</span>
                </div>
              )}
              {change.parsed_changes?.checksum && (
                <div>
                  <span className="text-gray-500">Checksum</span>
                  <p className="text-gray-600 font-mono text-[10px] mt-0.5 truncate">{change.parsed_changes.checksum.substring(0, 32)}...</p>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

