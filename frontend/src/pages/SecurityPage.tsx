import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ShieldCheck, CheckCircle, RefreshCw, Filter, Clock, Tag, Loader2, Info, AlertTriangle } from 'lucide-react'
import { securityApi, changesApi } from '@/services/api'
import { useAuthStore } from '@/app/store'
import { TermTooltip } from '@/components/common/TermTooltip'
import { ModuleGuide } from '@/components/common/ModuleGuide'
import { cn, severityBadgeClass, timeAgo, formatLocalDateTime } from '@/utils'
import type { SecurityFindingItem, ChangeRequest } from '@/types'

export function formatSecurityRulePort(evidence?: Record<string, unknown>): string | null {
  const rule = evidence?.rule as Record<string, unknown> | undefined
  const rawPort = evidence?.port
  if (rawPort !== undefined && rawPort !== null && String(rawPort) !== '') {
    return String(rawPort)
  }
  const fp = rule?.from_port
  const tp = rule?.to_port
  if (fp !== undefined && fp !== null) {
    return `port ${String(fp)}${tp !== undefined && tp !== null && String(tp) !== String(fp) ? `-${String(tp)}` : ''}`
  }
  return null
}

export function SecurityPage() {
  const { user } = useAuthStore()
  const canResolve = user?.role === 'admin' || user?.role === 'reviewer'
  const [selectedChangeId, setSelectedChangeId] = useState<string>('all')
  const [sourceFilter, setSourceFilter] = useState<string>('all')
  const [includeResolved, setIncludeResolved] = useState(false)
  const [resolvingId, setResolvingId] = useState<string | null>(null)
  const [actionMsg, setActionMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null)

  const { data: changes } = useQuery<ChangeRequest[]>({
    queryKey: ['changes'],
    queryFn: () => changesApi.list(),
  })

  const { data: findings, isLoading, isError, error, refetch } = useQuery<SecurityFindingItem[]>({
    queryKey: ['security-findings', selectedChangeId, sourceFilter, includeResolved],
    queryFn: () => securityApi.findings(includeResolved, selectedChangeId, sourceFilter),
    retry: false,
  })

  const handleResolve = async (findingId: string) => {
    setResolvingId(findingId)
    setActionMsg(null)
    try {
      await securityApi.resolve(findingId)
      setActionMsg({ type: 'success', text: 'Security finding marked as verified & resolved (audit trail recorded).' })
      await refetch()
    } catch (err: any) {
      setActionMsg({ type: 'error', text: err?.response?.data?.detail || 'Failed to resolve security finding.' })
    } finally {
      setResolvingId(null)
    }
  }

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-white flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-indigo-400" />
            Security Intelligence
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Deterministic static rule evaluation for <TermTooltip term="CIDR" />, IAM privileges, encryption, and public storage exposure.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-1.5 text-xs text-gray-400 cursor-pointer">
            <input
              type="checkbox"
              checked={includeResolved}
              onChange={(e) => setIncludeResolved(e.target.checked)}
              className="rounded border-gray-800 bg-gray-900 text-indigo-600 focus:ring-0"
            />
            Show resolved
          </label>

          <div className="flex items-center gap-1.5 bg-gray-900 border border-gray-800 rounded-lg px-2.5 py-1.5 max-w-full min-w-0">
            <Filter className="w-3.5 h-3.5 text-gray-400 flex-shrink-0" />
            <select
              value={selectedChangeId}
              onChange={(e) => setSelectedChangeId(e.target.value)}
              className="bg-transparent text-xs text-gray-200 border-none focus:outline-none cursor-pointer max-w-[240px] sm:max-w-xs truncate"
              data-testid="security-change-filter"
            >
              <option value="all" className="bg-gray-900 text-gray-200">
                All Changes &amp; Baselines
              </option>
              {changes?.map((c) => (
                <option key={c.id} value={c.id} className="bg-gray-900 text-gray-200">
                  {c.title}
                </option>
              ))}
            </select>
          </div>

          <select
            value={sourceFilter}
            onChange={(e) => setSourceFilter(e.target.value)}
            className="input text-xs py-1.5 w-auto"
            data-testid="security-source-filter"
          >
            <option value="all">All Sources</option>
            <option value="terraform_plan">Terraform Plan</option>
            <option value="aws_live_config">Live AWS Config</option>
          </select>

          <button onClick={() => refetch()} className="btn-secondary text-xs py-1.5 px-3">
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      <ModuleGuide
        moduleLabel="Module 09 · Security Posture Rules"
        basis="rule_based"
        what="Evaluates parsed AWS resources against explainable rules SEC-001 through SEC-005 for public exposure and missing encryption."
        why="Open SSH/DB ports (0.0.0.0/0), wildcard IAM policies, or unencrypted storage can immediately lead to data breaches."
        how="Filter findings by Change Request, review 'Why it matters' and 'Recommended Fix', then click 'Mark Resolved' once verified."
      />

      {/* Scanner Scope Disclaimer */}
      <div className="p-3.5 rounded-lg bg-indigo-500/5 border border-indigo-500/20 text-xs text-gray-400 flex items-start gap-2.5">
        <Info className="w-4 h-4 text-indigo-400 flex-shrink-0 mt-0.5" />
        <span>
          <strong className="text-indigo-300">Explainable Pre-Deployment Rules:</strong> ATLAS runs deterministic policy rules
          (<code className="text-indigo-300">SEC-001</code> to <code className="text-indigo-300">SEC-005</code>) directly on parsed Terraform plan attributes.
          It provides pre-merge posture guardrails and does not replace a full enterprise runtime CSPM scanner.
        </span>
      </div>

      {/* Implemented Security Policies Overview */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <div className="atlas-card p-3.5">
          <p className="text-[11px] text-gray-500">Public Ingress</p>
          <p className="text-base font-bold text-white mt-0.5">SEC-001</p>
          <p className="text-[11px] text-gray-400 mt-1">Flags 0.0.0.0/0 &amp; ::/0 rules on create/update</p>
        </div>
        <div className="atlas-card p-3.5">
          <p className="text-[11px] text-gray-500">IAM Least Privilege</p>
          <p className="text-base font-bold text-white mt-0.5">SEC-002</p>
          <p className="text-[11px] text-gray-400 mt-1">Inspects IAM policy JSON for wildcard (*)</p>
        </div>
        <div className="atlas-card p-3.5">
          <p className="text-[11px] text-gray-500">Encryption At Rest</p>
          <p className="text-base font-bold text-white mt-0.5">SEC-003</p>
          <p className="text-[11px] text-gray-400 mt-1">Checks EBS, RDS &amp; S3 encryption config</p>
        </div>
        <div className="atlas-card p-3.5">
          <p className="text-[11px] text-gray-500">Public S3 Exposure</p>
          <p className="text-base font-bold text-white mt-0.5">SEC-004</p>
          <p className="text-[11px] text-gray-400 mt-1">Flags public ACLs &amp; disabled block flags</p>
        </div>
        <div className="atlas-card p-3.5">
          <p className="text-[11px] text-gray-500">Public Databases</p>
          <p className="text-base font-bold text-white mt-0.5">SEC-005</p>
          <p className="text-[11px] text-gray-400 mt-1">Flags publicly_accessible = true on RDS</p>
        </div>
      </div>

      {actionMsg && (
        <div
          className={cn(
            'p-3 rounded-lg border text-xs',
            actionMsg.type === 'error'
              ? 'bg-red-950/30 border-red-800/50 text-red-300'
              : 'bg-emerald-950/30 border-emerald-800/40 text-emerald-300'
          )}
          data-testid={actionMsg.type === 'error' ? 'security-action-error' : 'security-action-success'}
        >
          {actionMsg.text}
        </div>
      )}

      {/* Active Findings */}
      <div className="atlas-card p-5">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-semibold text-gray-200">
            Security Findings
            {findings && <span className="ml-2 text-xs font-normal text-gray-500">({findings.length} findings)</span>}
          </h2>
          {selectedChangeId !== 'all' && (
            <span className="text-xs text-indigo-400 bg-indigo-500/10 px-2 py-0.5 rounded border border-indigo-500/20">
              Filtered by Change ID: {selectedChangeId.substring(0, 8)}...
            </span>
          )}
        </div>

        {isLoading ? (
          <div className="space-y-3">
            {[...Array(3)].map((_, i) => (
              <div key={i} className="skeleton h-14 w-full rounded" />
            ))}
          </div>
        ) : isError ? (
          <div className="p-6 text-center space-y-2 text-xs" data-testid="security-error-state">
            <AlertTriangle className="w-7 h-7 text-red-400 mx-auto" />
            <p className="text-red-300 font-medium">Failed to load security findings</p>
            <p className="text-gray-500">{(error as Error)?.message || 'Backend API unavailable.'}</p>
            <button type="button" onClick={() => refetch()} className="btn-secondary text-xs mx-auto">
              Retry
            </button>
          </div>
        ) : !findings || findings.length === 0 ? (
          <div className="text-center py-8 text-gray-500 text-xs">
            <CheckCircle className="w-8 h-8 mx-auto mb-2 text-emerald-500" />
            <p className="text-gray-300 font-medium">No Open Security Vulnerabilities</p>
            <p className="text-gray-500 mt-0.5">
              {selectedChangeId !== 'all'
                ? 'This change request passes all active ATLAS static security checks.'
                : 'All analyzed infrastructure configurations pass active ATLAS static security checks.'}
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {findings.map((f: SecurityFindingItem) => {
              const rule = f.evidence?.rule as Record<string, unknown> | undefined
              const proto = (f.evidence?.protocol || (rule?.protocol ? String(rule.protocol).toUpperCase() : null)) as string | null
              const port = formatSecurityRulePort(f.evidence)
              const cidrs = (f.evidence?.cidr_blocks || rule?.cidr_blocks) as string[] | undefined
              const why = f.evidence?.why_it_matters as string | undefined
              const source = String(f.evidence?.detection_source || 'terraform_plan')
              const confidence = f.evidence?.confidence ? Math.round(Number(f.evidence.confidence) * 100) : null
              const potentialImpact = f.evidence?.potential_impact as string | undefined

              return (
                <div key={f.id} className="p-4 rounded-lg bg-gray-950 border border-gray-800 space-y-2.5" data-testid={`security-finding-${f.id}`}>
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className={severityBadgeClass(f.severity)}>{f.severity.toUpperCase()}</span>
                      <span className="font-mono text-xs text-indigo-400">{f.check_id}</span>
                      <span className={cn(
                        'text-[10px] font-mono px-1.5 py-0.5 rounded border',
                        source === 'aws_live_config'
                          ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20'
                          : 'bg-gray-900 text-gray-300 border-gray-700'
                      )}>
                        {source === 'aws_live_config' ? 'LIVE AWS CONFIG' : 'TERRAFORM PLAN'}
                      </span>
                      {confidence !== null && (
                        <span className="text-[10px] font-mono text-gray-500">{confidence}% confidence</span>
                      )}
                      <span className="text-sm font-medium text-gray-200">{f.title}</span>

                      {proto && (
                        <span className="px-2 py-0.5 rounded bg-gray-900 border border-gray-800 text-[11px] font-mono text-amber-400">
                          {proto} {port || ''}
                        </span>
                      )}

                      {cidrs && cidrs.length > 0 && (
                        <span className="px-1.5 py-0.5 rounded bg-red-950/40 border border-red-800/40 text-[10px] font-mono text-red-400">
                          {cidrs.join(', ')}
                        </span>
                      )}
                    </div>

                    <div className="flex items-center gap-3 flex-shrink-0">
                      <div className="flex items-center gap-1.5 text-xs text-gray-500" title={`UTC: ${f.found_at || f.created_at}`}>
                        <Clock className="w-3.5 h-3.5 text-gray-600" />
                        <span>{timeAgo(f.found_at || f.created_at || '')}</span>
                        <span className="text-[11px] text-gray-600">({formatLocalDateTime(f.found_at || f.created_at)})</span>
                      </div>

                      {f.is_resolved ? (
                        <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-emerald-500/15 text-emerald-400 border border-emerald-500/20">
                          VERIFIED RESOLVED
                        </span>
                      ) : canResolve ? (
                        <button
                          type="button"
                          disabled={resolvingId === f.id}
                          onClick={() => handleResolve(f.id)}
                          className="btn-secondary text-[11px] py-1 px-2.5 flex items-center gap-1 text-emerald-300"
                          data-testid={`btn-resolve-security-${f.id}`}
                        >
                          {resolvingId === f.id ? <Loader2 className="w-3 h-3 animate-spin" /> : <CheckCircle className="w-3 h-3" />}
                          Mark Resolved
                        </button>
                      ) : (
                        <span
                          className="px-2 py-0.5 rounded text-[10px] font-mono bg-gray-900 text-gray-400 border border-gray-700"
                          data-testid={`security-resolve-restricted-${f.id}`}
                        >
                          Sign-off: Admin / Reviewer
                        </span>
                      )}
                    </div>
                  </div>

                  {why && (
                    <p className="text-xs text-amber-300/90">Why it matters: {why}</p>
                  )}
                  {potentialImpact && potentialImpact !== f.description && (
                    <p className="text-xs text-gray-400">Potential impact: {potentialImpact}</p>
                  )}

                  {f.affected_resources && f.affected_resources.length > 0 && (
                    <div className="flex items-center gap-1.5 text-xs text-gray-400 flex-wrap">
                      <Tag className="w-3 h-3 text-gray-500" />
                      <span className="text-gray-500">Resource:</span>
                      {f.affected_resources.map((res: string) => (
                        <span key={res} className="font-mono text-xs text-gray-300 bg-gray-900 px-1.5 py-0.5 rounded border border-gray-800">
                          {res}
                        </span>
                      ))}
                    </div>
                  )}

                  <div className="text-xs text-gray-400 leading-relaxed pl-2.5 border-l-2 border-indigo-500/40 bg-gray-900/40 p-2 rounded-r">
                    <span className="font-semibold text-gray-300">Recommended Fix: </span>
                    {f.remediation}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
