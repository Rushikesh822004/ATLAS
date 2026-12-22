import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft, AlertTriangle,
  CheckCircle, XCircle, Info, Network,
  ShieldCheck, Loader2, ExternalLink,
  DollarSign, TrendingUp, ChevronDown, ChevronRight,
  Sliders, Zap, ShieldAlert
} from 'lucide-react'
import { changesApi, passportsApi, costApi, governanceApi, securityApi } from '@/services/api'
import { useAuthStore } from '@/app/store'
import { DependencyGraphView } from '@/components/graph/DependencyGraphView'
import { TermTooltip } from '@/components/common/TermTooltip'
import { ModuleGuide } from '@/components/common/ModuleGuide'
import { cn, timeAgo, changeStatusConfig, severityBadgeClass, formatDate, getApiErrorMessage } from '@/utils'
import type { RiskFinding } from '@/types'

function RiskFindingCard({ finding }: { finding: RiskFinding }) {
  const [expanded, setExpanded] = useState(false)
  const whyItMatters = (finding.evidence as Record<string, unknown>)?.why_it_matters as string | undefined

  return (
    <div
      onClick={() => setExpanded((v) => !v)}
      className="atlas-card p-4 cursor-pointer hover:border-indigo-500/40 transition-colors"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className={cn('w-4 h-4 flex-shrink-0 mt-0.5', {
          'text-red-400': finding.severity === 'critical',
          'text-orange-400': finding.severity === 'high',
          'text-yellow-400': finding.severity === 'medium',
          'text-blue-400': finding.severity === 'low',
          'text-gray-400': finding.severity === 'info',
        })} />
        <div className="flex-1 min-w-0">
          <div className="flex items-center justify-between gap-2 mb-1">
            <div className="flex items-center gap-2 flex-wrap">
              <span className={severityBadgeClass(finding.severity)}>{finding.severity.toUpperCase()}</span>
              <span className="text-xs text-gray-500">{finding.category.replace('_', ' ')}</span>
              <span className="text-xs text-gray-600">Confidence: {Math.round(finding.confidence * 100)}%</span>
            </div>
            {expanded ? <ChevronDown className="w-3.5 h-3.5 text-gray-500" /> : <ChevronRight className="w-3.5 h-3.5 text-gray-500" />}
          </div>
          <h4 className="text-sm font-medium text-gray-200">{finding.title}</h4>
          <p className="text-xs text-gray-400 mt-1">{finding.description}</p>
          {whyItMatters && (
            <p className="text-[11px] text-amber-300/90 mt-1">Why it matters: {whyItMatters}</p>
          )}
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
          {expanded && Object.keys(finding.evidence || {}).length > 0 && (
            <div className="mt-2 p-2.5 rounded bg-gray-950 border border-gray-800">
              <span className="text-[10px] font-semibold text-gray-500 uppercase block mb-1">Advanced Evidence Payload</span>
              <pre className="text-[10px] font-mono text-gray-400 overflow-x-auto">
                {JSON.stringify(finding.evidence, null, 2)}
              </pre>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export function ChangeDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { user } = useAuthStore()
  const isAdmin = user?.role === 'admin'

  const [isGeneratingPassport, setIsGeneratingPassport] = useState(false)
  const [generateError, setGenerateError] = useState<string | null>(null)
  const [generateSuccess, setGenerateSuccess] = useState<string | null>(null)

  const { data: change, isLoading, error } = useQuery({
    queryKey: ['change', id],
    queryFn: () => changesApi.get(id!),
    enabled: !!id,
  })

  const {
    data: costReport,
    isLoading: isLoadingCost,
    isError: isErrorCost,
    error: costError,
    refetch: refetchCost,
  } = useQuery({
    queryKey: ['change-cost', id],
    queryFn: () => costApi.getByChangeId(id!),
    enabled: !!id,
    retry: false,
  })

  const {
    data: eligibility,
    isError: isErrorEligibility,
    error: eligibilityError,
    refetch: refetchEligibility,
  } = useQuery({
    queryKey: ['change-eligibility', id],
    queryFn: () => governanceApi.checkEligibility(id!),
    enabled: !!id,
    retry: false,
  })

  const {
    data: secFindings,
    isError: isErrorSecFindings,
    error: secFindingsError,
    refetch: refetchSecFindings,
  } = useQuery({
    queryKey: ['change-security', id],
    queryFn: () => securityApi.findings(true, id!),
    enabled: !!id,
    retry: false,
  })

  const handleGeneratePassport = async () => {
    if (!id || isGeneratingPassport) return
    setIsGeneratingPassport(true)
    setGenerateError(null)
    setGenerateSuccess(null)
    try {
      const generated = await passportsApi.generate(id)
      setGenerateSuccess(`Passport ${generated.passport_number} successfully issued and cryptographically signed.`)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['change', id] }),
        queryClient.invalidateQueries({ queryKey: ['change-eligibility', id] }),
        queryClient.invalidateQueries({ queryKey: ['passports'] }),
        queryClient.invalidateQueries({ queryKey: ['dashboard-stats'] }),
      ])
    } catch (err: any) {
      const msg = err.response?.data?.detail || err.message || 'Failed to generate Consequence Passport'
      setGenerateError(msg)
    } finally {
      setIsGeneratingPassport(false)
    }
  }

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
    <div className="p-6 max-w-7xl mx-auto space-y-5">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <button onClick={() => navigate('/changes')} className="p-1.5 rounded-lg hover:bg-gray-800 text-gray-500 hover:text-gray-300">
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div>
            <h1 className="text-xl font-bold text-white">{change.title}</h1>
            <div className="flex items-center gap-3 mt-1 flex-wrap">
              <span className={cn('text-xs px-2 py-0.5 rounded-md font-medium', statusCfg.color, statusCfg.bg)}>
                {statusCfg.label}
              </span>
              <span className="text-xs text-gray-500">Submitted {timeAgo(change.created_at)}</span>
              {change.passport && (
                <span className="text-xs px-2 py-0.5 rounded-md bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 font-mono flex items-center gap-1" data-testid="header-passport-badge">
                  <ShieldCheck className="w-3 h-3" />
                  {change.passport.passport_number}
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Connected Pipeline Quick Actions */}
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => navigate(`/simulator?changeId=${change.id}`)}
            className="btn-secondary text-xs flex items-center gap-1.5 py-1.5"
          >
            <Sliders className="w-3.5 h-3.5 text-indigo-400" />
            Compare Alternative
          </button>
          <button
            type="button"
            onClick={() => navigate(`/chaos?changeId=${change.id}`)}
            className="btn-secondary text-xs flex items-center gap-1.5 py-1.5"
          >
            <Zap className="w-3.5 h-3.5 text-amber-400" />
            Run Chaos Test
          </button>
          <button
            type="button"
            onClick={() => navigate(`/governance?changeId=${change.id}`)}
            className="btn-primary text-xs flex items-center gap-1.5 py-1.5"
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            {isAdmin ? 'Governance Gate' : 'Submit for Approval (Governance Gate)'}
          </button>
        </div>
      </div>

      <ModuleGuide
        moduleLabel="Modules 01–03, 08, 09, 11–12 · Connected Assessment Report"
        basis="rule_based"
        what="Brings together parsed Terraform diff, dependency graph blast radius, risk findings, security alerts, estimated cost, Passport, and Governance."
        why="All consequences are tied to this single Change ID so cost spikes, security holes, and approval blockers appear in one place."
        how="Click graph nodes to trace dependencies, expand Risk cards for 'Why it matters', issue a Passport on the right, then open Governance."
      />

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

          {/* Pre-Deployment Cost Impact & Variance (Module 08) */}
          {isLoadingCost ? (
            <div className="atlas-card p-5"><div className="skeleton h-28 rounded" /></div>
          ) : isErrorCost ? (
            <div className="atlas-card p-5 border-red-500/20 flex items-center justify-between gap-3 text-xs text-red-300" data-testid="change-cost-error">
              <span className="flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-red-400 flex-shrink-0" />
                Failed to load cost impact: {getApiErrorMessage(costError, 'Unable to estimate plan cost.')}
              </span>
              <button type="button" onClick={() => refetchCost()} className="btn-secondary text-[11px] py-1 px-2.5">
                Retry
              </button>
            </div>
          ) : costReport ? (
            <div className="atlas-card p-5 space-y-4" data-testid="change-cost-impact">
              <div className="flex items-center justify-between pb-3 border-b border-gray-800">
                <div className="flex items-center gap-2">
                  <DollarSign className="w-4 h-4 text-emerald-400" />
                  <h2 className="text-sm font-semibold text-gray-200">Pre-Deployment Cost Impact</h2>
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                    Module 08
                  </span>
                  <span className={cn(
                    'text-[10px] font-mono px-1.5 py-0.5 rounded border',
                    costReport.pricing_mode?.includes('AWS PRICING API')
                      ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20'
                      : 'bg-amber-500/10 text-amber-300 border-amber-500/20'
                  )}>
                    {costReport.pricing_mode?.includes('AWS PRICING API') ? 'LIVE' : 'STATIC ESTIMATE'}
                  </span>
                </div>
                <span
                  className={cn('text-xs font-semibold px-2 py-0.5 rounded', {
                    'bg-red-500/10 text-red-400 border border-red-500/20': costReport.monthly_net_delta > 0,
                    'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20': costReport.monthly_net_delta < 0,
                    'bg-gray-800 text-gray-400': costReport.monthly_net_delta === 0,
                  })}
                  data-testid="cost-net-delta-badge"
                >
                  {costReport.monthly_net_delta > 0 ? '+' : ''}${costReport.monthly_net_delta.toFixed(2)}/mo
                </span>
              </div>

              <div className="grid grid-cols-3 gap-3 text-center">
                <div className="p-3 rounded bg-gray-900/60 border border-gray-800">
                  <span className="text-[11px] text-gray-500 block mb-0.5">Baseline Monthly</span>
                  <span className="text-sm font-bold text-gray-300" data-testid="cost-total-before">
                    ${costReport.total_monthly_before.toFixed(2)}/mo
                  </span>
                </div>
                <div className="p-3 rounded bg-gray-900/60 border border-gray-800">
                  <span className="text-[11px] text-gray-500 block mb-0.5">Proposed Monthly</span>
                  <span className="text-sm font-bold text-white" data-testid="cost-total-after">
                    ${costReport.total_monthly_after.toFixed(2)}/mo
                  </span>
                </div>
                <div className="p-3 rounded bg-gray-900/60 border border-gray-800">
                  <span className="text-[11px] text-gray-500 block mb-0.5">Percentage Variance</span>
                  <span
                    className={cn('text-sm font-bold', {
                      'text-red-400': costReport.monthly_net_delta > 0,
                      'text-emerald-400': costReport.monthly_net_delta < 0,
                      'text-gray-300': costReport.monthly_net_delta === 0,
                    })}
                    data-testid="cost-percent-change"
                  >
                    {costReport.percentage_change > 0 ? '+' : ''}
                    {costReport.percentage_change.toFixed(1)}%
                  </span>
                </div>
              </div>

              {costReport.anomalies?.length > 0 && (
                <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 space-y-1.5" data-testid="change-cost-anomalies">
                  <div className="flex items-center gap-1.5 text-red-400 text-xs font-semibold">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    <span>Cost Anomaly Detected</span>
                  </div>
                  {costReport.anomalies.map((anomaly, i) => (
                    <p key={i} className="text-[11px] text-red-300 leading-relaxed pl-5">{anomaly}</p>
                  ))}
                </div>
              )}

              {costReport.rightsizing_recommendations?.length > 0 && (
                <div className="p-3 rounded-lg bg-indigo-500/10 border border-indigo-500/20 space-y-1.5" data-testid="change-cost-recommendations">
                  <div className="flex items-center gap-1.5 text-indigo-400 text-xs font-semibold">
                    <TrendingUp className="w-3.5 h-3.5" />
                    <span>Right-Sizing Observation</span>
                  </div>
                  {costReport.rightsizing_recommendations.map((rec, i) => (
                    <p key={i} className="text-[11px] text-indigo-300 leading-relaxed pl-5">{rec}</p>
                  ))}
                </div>
              )}

              {costReport.items?.length > 0 && (
                <div className="space-y-2 pt-1">
                  <span className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider block">
                    Resource Line-Item Variance
                  </span>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs" data-testid="change-cost-items-table">
                      <thead className="text-[10px] uppercase text-gray-500 border-b border-gray-800">
                        <tr>
                          <th className="py-1.5 px-2">Resource</th>
                          <th className="py-1.5 px-2">Action</th>
                          <th className="py-1.5 px-2">Before</th>
                          <th className="py-1.5 px-2">After</th>
                          <th className="py-1.5 px-2">Delta</th>
                          <th className="py-1.5 px-2">Notes</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-800/40">
                        {costReport.items.map((item, idx) => (
                          <tr key={idx} className="hover:bg-gray-800/20">
                            <td className="py-2 px-2 font-mono text-[11px] text-gray-200 truncate max-w-[180px]" title={item.address}>
                              {item.address}
                            </td>
                            <td className="py-2 px-2">
                              <span className="text-[10px] font-mono px-1 py-0.5 rounded uppercase bg-gray-800 text-gray-300">
                                {item.action}
                              </span>
                            </td>
                            <td className="py-2 px-2 text-gray-400 font-mono text-[11px]">
                              ${item.cost_before.toFixed(2)}
                            </td>
                            <td className="py-2 px-2 text-white font-mono text-[11px]">
                              ${item.cost_after.toFixed(2)}
                            </td>
                            <td className="py-2 px-2 font-semibold font-mono text-[11px]">
                              <span
                                className={cn({
                                  'text-red-400': item.delta > 0,
                                  'text-emerald-400': item.delta < 0,
                                  'text-gray-400': item.delta === 0,
                                })}
                              >
                                {item.delta > 0 ? '+' : ''}${item.delta.toFixed(2)}
                              </span>
                            </td>
                            <td className="py-2 px-2 text-[11px] text-gray-400 truncate max-w-xs" title={item.notes}>
                              {item.notes}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              <div className="pt-2 border-t border-gray-800 text-[10px] text-gray-500 leading-normal">
                * Cost estimates modeled using static AWS US-East-1 on-demand reference rates (730 hrs/month). This does not reflect live AWS Cost Explorer billing.
              </div>
            </div>
          ) : null}

          {/* Interactive Dependency Graph & Blast Radius */}
          {assessment?.dependency_graph && (
            <div className="atlas-card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
                  <Network className="w-4 h-4 text-indigo-400" />
                  Infrastructure Dependency Topology &amp; <TermTooltip term="Blast Radius" />
                </h2>
                <span className="text-[11px] text-gray-500">Click any node for upstream/downstream impact</span>
              </div>
              <DependencyGraphView
                topology={assessment.dependency_graph as any}
                highlightedBlastRadius={Object.keys(assessment.blast_radius || {})}
              />
            </div>
          )}

          {/* Security Findings for this Change */}
          {isErrorSecFindings && (
            <div className="atlas-card p-4 border-red-500/20 flex items-center justify-between gap-3 text-xs text-red-300" data-testid="change-security-error">
              <span className="flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-red-400 flex-shrink-0" />
                Failed to load security findings: {getApiErrorMessage(secFindingsError, 'Security query failed.')}
              </span>
              <button type="button" onClick={() => refetchSecFindings()} className="btn-secondary text-[11px] py-1 px-2.5">
                Retry
              </button>
            </div>
          )}
          {secFindings && secFindings.length > 0 && (
            <div className="atlas-card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
                  <ShieldAlert className="w-4 h-4 text-red-400" />
                  Security Posture Findings ({secFindings.length})
                </h2>
                <button
                  type="button"
                  onClick={() => navigate('/security')}
                  className="text-xs text-indigo-400 hover:underline"
                >
                  Manage in Security →
                </button>
              </div>
              <div className="space-y-2">
                {secFindings.map((sf) => (
                  <div key={sf.id} className="p-3 rounded-lg bg-gray-950 border border-gray-800 text-xs flex items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className={severityBadgeClass(sf.severity)}>{sf.check_id} · {sf.severity.toUpperCase()}</span>
                        <span className="font-medium text-white">{sf.title}</span>
                      </div>
                      <p className="text-gray-400 mt-1">{sf.remediation}</p>
                    </div>
                    {sf.is_resolved && (
                      <span className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-400">RESOLVED</span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Risk Findings */}
          {assessment && (
            <div className="atlas-card p-5">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h2 className="text-sm font-semibold text-gray-200">Risk Findings</h2>
                  <p className="text-[11px] text-gray-500">Click any finding card to inspect raw technical evidence</p>
                </div>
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

              <div className="mt-3 flex items-start gap-2 p-2 rounded bg-gray-800/50">
                <Info className="w-3 h-3 text-gray-600 flex-shrink-0 mt-0.5" />
                <p className="text-[10px] text-gray-500">{assessment.summary?.analysis_note}</p>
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

          {/* Governance Gate Summary Card */}
          {isErrorEligibility ? (
            <div className="atlas-card p-4 border-red-500/20 text-xs text-red-300 space-y-2" data-testid="change-governance-error">
              <p>Failed to evaluate governance gate: {getApiErrorMessage(eligibilityError, 'Eligibility check failed.')}</p>
              <button type="button" onClick={() => refetchEligibility()} className="btn-secondary text-[11px] py-1 px-2.5">
                Retry
              </button>
            </div>
          ) : eligibility && (
            <div className="atlas-card p-5 space-y-3" data-testid="change-governance-summary">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Governance Gate</h3>
                <span className={cn('text-[10px] font-mono px-2 py-0.5 rounded font-bold', eligibility.is_eligible ? 'bg-emerald-500/15 text-emerald-400' : 'bg-red-500/15 text-red-400')}>
                  {eligibility.decision}
                </span>
              </div>
              <p className="text-xs text-gray-400">
                Approvals: <strong className="text-white">{eligibility.approvals_received}</strong> / {eligibility.approvals_required} required
              </p>
              <button
                type="button"
                onClick={() => navigate(`/governance?changeId=${change.id}`)}
                className="btn-secondary w-full justify-center text-xs py-1.5"
              >
                Open Approval Gate →
              </button>
            </div>
          )}

          {/* Cloud Consequence Passport Card */}
          <div className="atlas-card p-5" data-testid="passport-section">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider flex items-center gap-1.5">
                <ShieldCheck className="w-3.5 h-3.5 text-indigo-400" />
                Consequence Passport
              </h3>
              {change.passport && (
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 font-medium">
                  ISSUED
                </span>
              )}
            </div>

            {generateSuccess && (
              <div className="mb-3 p-2.5 rounded bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-300 flex items-start gap-2" data-testid="passport-generate-success">
                <CheckCircle className="w-4 h-4 text-emerald-400 flex-shrink-0 mt-0.5" />
                <div>
                  <p className="font-medium">Passport Generated Successfully</p>
                  <p className="text-[11px] text-emerald-400/80 mt-0.5">{generateSuccess}</p>
                </div>
              </div>
            )}

            {generateError && (
              <div className="mb-3 p-2.5 rounded bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-start gap-2" data-testid="passport-generate-error">
                <AlertTriangle className="w-4 h-4 text-red-400 flex-shrink-0 mt-0.5" />
                <div>
                  <p className="font-medium">Generation Failed</p>
                  <p className="text-[11px] text-red-400/80 mt-0.5">{generateError}</p>
                </div>
              </div>
            )}

            {change.passport ? (
              <div className="space-y-3" data-testid="passport-details">
                <div>
                  <span className="text-[11px] text-gray-500">Passport Number</span>
                  <p className="font-mono text-xs font-semibold text-white mt-0.5" data-testid="passport-number">
                    {change.passport.passport_number}
                  </p>
                </div>
                <div>
                  <span className="text-[11px] text-gray-500">Cryptographic Content Hash</span>
                  <p className="font-mono text-[10px] text-indigo-300/80 mt-0.5 truncate bg-gray-900/60 p-1.5 rounded border border-gray-800" title={change.passport.content_hash}>
                    {change.passport.content_hash}
                  </p>
                </div>
                <div className="flex justify-between text-xs pt-1 border-t border-gray-800/60">
                  <span className="text-gray-500">Issued Date</span>
                  <span className="text-gray-400">
                    {change.passport.issued_at ? formatDate(change.passport.issued_at) : 'Not recorded'}
                  </span>
                </div>
                <div className="pt-2">
                  <button
                    onClick={() => navigate('/passports')}
                    className="btn-secondary w-full text-xs flex items-center justify-center gap-1.5 py-2"
                    data-testid="btn-view-passport"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    View in Passport Registry
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-3">
                <p className="text-xs text-gray-400 leading-relaxed">
                  Generate a cryptographically signed <TermTooltip term="HMAC-SHA256" /> release artifact certifying this change&apos;s blast radius and safety envelope.
                </p>
                {!assessment ? (
                  <div className="p-2 rounded bg-amber-500/5 border border-amber-500/20 text-[11px] text-amber-400/90">
                    Risk assessment must be completed before a Consequence Passport can be generated.
                  </div>
                ) : !isAdmin ? (
                  <div className="space-y-2.5">
                    <div
                      className="p-2.5 rounded bg-amber-500/10 border border-amber-500/20 text-[11px] text-amber-300"
                      data-testid="passport-admin-only-notice"
                    >
                      Issuing signed Consequence Passports requires <strong>Admin</strong> privileges. Submit this assessed change for Admin review.
                    </div>
                    <button
                      type="button"
                      onClick={() => navigate(`/governance?changeId=${change.id}`)}
                      className="btn-primary w-full text-xs flex items-center justify-center gap-1.5 py-2"
                    >
                      <ShieldCheck className="w-3.5 h-3.5" />
                      Submit for Approval
                    </button>
                  </div>
                ) : (
                  <button
                    onClick={handleGeneratePassport}
                    disabled={isGeneratingPassport}
                    className="btn-primary w-full text-xs flex items-center justify-center gap-2 py-2"
                    data-testid="btn-generate-passport"
                  >
                    {isGeneratingPassport ? (
                      <>
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        Signing &amp; Generating...
                      </>
                    ) : (
                      <>
                        <ShieldCheck className="w-3.5 h-3.5" />
                        Generate Consequence Passport
                      </>
                    )}
                  </button>
                )}
              </div>
            )}
          </div>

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
