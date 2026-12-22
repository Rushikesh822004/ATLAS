import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  DollarSign,
  TrendingUp,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  Info,
  Layers,
  ShieldAlert,
  Server,
  Database,
  HardDrive,
  Network,
  Globe,
} from 'lucide-react'
import { changesApi, costApi } from '@/services/api'
import { ModuleGuide } from '@/components/common/ModuleGuide'
import { cn, getApiErrorMessage } from '@/utils'
import type { CostSummaryResponse } from '@/types'

function getResourceIcon(type: string) {
  if (type.includes('instance') && !type.includes('rds')) return Server
  if (type.includes('rds') || type.includes('db')) return Database
  if (type.includes('ebs') || type.includes('volume') || type.includes('s3')) return HardDrive
  if (type.includes('lb') || type.includes('nat_gateway') || type.includes('vpc')) return Network
  return Layers
}

const REGIONS = [
  { value: 'us-east-1', label: 'US East (N. Virginia) · us-east-1 (1.00x)' },
  { value: 'us-west-2', label: 'US West (Oregon) · us-west-2 (1.00x)' },
  { value: 'eu-west-1', label: 'Europe (Ireland) · eu-west-1 (1.08x)' },
  { value: 'eu-central-1', label: 'Europe (Frankfurt) · eu-central-1 (1.12x)' },
  { value: 'ap-south-1', label: 'Asia Pacific (Mumbai) · ap-south-1 (1.05x)' },
  { value: 'ap-southeast-1', label: 'Asia Pacific (Singapore) · ap-southeast-1 (1.10x)' },
]

export function CostPage() {
  const [region, setRegion] = useState('us-east-1')
  const [selectedChangeId, setSelectedChangeId] = useState<string>('')

  const {
    data: changes,
    isError: isErrorChanges,
    error: changesError,
  } = useQuery({
    queryKey: ['changes'],
    queryFn: changesApi.list,
  })

  const {
    data: actualBilling,
    isLoading: isLoadingBilling,
    isError: isErrorBilling,
    error: billingError,
    refetch: refetchBilling,
  } = useQuery({
    queryKey: ['cost-actual-billing'],
    queryFn: () => costApi.getActualBilling(),
    retry: false,
  })

  const {
    data: costData,
    isLoading,
    isError,
    error,
    refetch,
    isFetching,
  } = useQuery<CostSummaryResponse>({
    queryKey: ['cost-summary', region, selectedChangeId],
    queryFn: () =>
      costApi.getSummary(
        region !== 'us-east-1' ? region : undefined,
        selectedChangeId || undefined
      ),
    retry: false,
  })

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-bold text-white">Cloud Cost Intelligence</h1>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              Module 08 · ESTIMATE
            </span>
          </div>
          <p className="text-xs text-gray-500 mt-1">
            Pre-deployment monthly &amp; hourly expenditure modeling, budget anomaly detection, and right-sizing analysis.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1.5 bg-gray-900 border border-gray-800 rounded-lg px-2.5 py-1.5 text-xs">
            <Globe className="w-3.5 h-3.5 text-indigo-400" />
            <select
              value={region}
              onChange={(e) => setRegion(e.target.value)}
              className="bg-transparent text-xs text-gray-200 focus:outline-none cursor-pointer"
              data-testid="select-cost-region"
            >
              {REGIONS.map((r) => (
                <option key={r.value} value={r.value} className="bg-gray-900 text-gray-200">
                  {r.label}
                </option>
              ))}
            </select>
          </div>

          <select
            value={selectedChangeId}
            onChange={(e) => setSelectedChangeId(e.target.value)}
            className="bg-gray-900 border border-gray-800 rounded-lg px-2.5 py-1.5 text-xs text-gray-200 focus:outline-none cursor-pointer max-w-[220px]"
            data-testid="select-cost-change"
          >
            <option value="">Latest Active Plan</option>
            {changes?.map((c) => (
              <option key={c.id} value={c.id}>
                {c.title}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => refetch()}
            disabled={isFetching}
            className="btn-secondary text-xs flex items-center gap-1.5 py-1.5"
            data-testid="btn-refresh-cost"
          >
            <RefreshCw className={cn('w-3.5 h-3.5', { 'animate-spin': isFetching })} />
            Refresh
          </button>
        </div>
      </div>

      <ModuleGuide
        moduleLabel="Cloud Cost Intelligence"
        basis="static_estimate"
        what="Calculates BEFORE/AFTER monthly and hourly infrastructure costs and highlights budget spikes or full-resource deletions."
        why="Seeing whether a server resize or Multi-AZ upgrade doubles your monthly bill prevents billing surprises after deployment."
        how="Select an AWS region or Change Request above to compare deltas. Unconfigured resource types remain excluded rather than zeroed."
      />

      {/* Reference Catalog Disclosures Banner */}
      <div
        className="p-4 rounded-lg bg-indigo-500/5 border border-indigo-500/20 text-xs text-gray-400 space-y-2"
        data-testid="cost-disclosure-banner"
      >
        <div className="flex items-center gap-2 text-indigo-300 font-semibold">
          <Info className="w-4 h-4 text-indigo-400 flex-shrink-0" />
          <span>Cost Modeling Methodology &amp; Reference Catalog Disclosures</span>
        </div>
        <ul className="list-disc list-inside space-y-1 text-gray-400 pl-1 leading-relaxed">
          <li>
            <strong className="text-gray-300">Static Reference Pricing Basis:</strong> Expenditure models are derived from
            standard AWS on-demand unit pricing cataloged as of November 15, 2024.
          </li>
          <li>
            <strong className="text-gray-300">Continuous Operational Model:</strong> Estimates assume steady-state execution
            with 730 operational hours per month and on-demand assumptions without Spot interruptions or Savings Plan offsets.
          </li>
          <li>
            <strong className="text-gray-300">Not Live AWS Billing:</strong> Figures reflect synthetic pre-deployment plan
            deltas and do not represent actual AWS Cost Explorer data or live billing telemetry.
          </li>
          <li>
            <strong className="text-gray-300">Coverage Boundaries:</strong> Unsupported resource types and unconfigured rates
            are excluded from totals rather than assumed zero-cost. Heuristic right-sizing checks reflect architectural observations,
            not guaranteed savings.
          </li>
        </ul>
      </div>

      {isLoading && (
        <div className="space-y-4" data-testid="cost-loading-skeleton">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {[...Array(3)].map((_, i) => (
              <div key={i} className="skeleton h-24 rounded-lg" />
            ))}
          </div>
          <div className="skeleton h-48 rounded-lg" />
          <div className="skeleton h-64 rounded-lg" />
        </div>
      )}

      {isError && (
        <div
          className="atlas-card p-6 border-red-500/20 flex flex-col items-center text-center space-y-3"
          data-testid="cost-error-state"
        >
          <AlertTriangle className="w-8 h-8 text-red-400" />
          <div>
            <h3 className="text-sm font-semibold text-white">Failed to Load Cost Summary</h3>
            <p className="text-xs text-red-400/80 mt-1">
              {(error as any)?.response?.data?.detail || (error as any)?.message || 'An error occurred while fetching cost intelligence.'}
            </p>
          </div>
          <button
            type="button"
            onClick={() => refetch()}
            className="btn-secondary text-xs flex items-center gap-1.5 mt-2"
            data-testid="btn-retry-cost"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Retry Query
          </button>
        </div>
      )}

      {costData && !isLoading && !isError && (
        <div className="space-y-6">
          <div className="p-4 rounded-lg bg-red-500/5 border border-red-500/20 text-xs text-red-300 flex items-center justify-between gap-2" data-testid="cost-changes-error" hidden={!isErrorChanges}>
            <span>Could not load change selector: {getApiErrorMessage(changesError, 'Unable to load changes.')}</span>
          </div>
          {/* Summary Cards */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4" data-testid="cost-summary-cards">
            <div className="atlas-card p-4 space-y-1">
              <div className="flex items-center justify-between text-xs text-gray-400">
                <span>Estimated Monthly Expenditure</span>
                <DollarSign className="w-4 h-4 text-emerald-400" />
              </div>
              <p className="text-2xl font-bold text-white tracking-tight" data-testid="summary-total-monthly">
                ${costData.total_estimated_monthly.toFixed(2)}
              </p>
              <div className="text-[11px] text-gray-500 flex items-center justify-between">
                <span>Hourly: <strong className="text-gray-300 font-mono">${(costData.total_estimated_hourly ?? costData.total_estimated_monthly / 730).toFixed(4)}/hr</strong></span>
                <span className="font-mono text-gray-400">{costData.currency || 'USD'}</span>
              </div>
            </div>

            <div className="atlas-card p-4 space-y-1">
              <div className="flex items-center justify-between text-xs text-gray-400">
                <span>Monthly Net Cost Delta</span>
                <TrendingUp className="w-4 h-4 text-indigo-400" />
              </div>
              <p
                className={cn('text-2xl font-bold tracking-tight', {
                  'text-red-400': costData.monthly_net_delta > 0,
                  'text-emerald-400': costData.monthly_net_delta < 0,
                  'text-gray-300': costData.monthly_net_delta === 0,
                })}
                data-testid="summary-net-delta"
              >
                {costData.monthly_net_delta > 0 ? '+' : ''}${costData.monthly_net_delta.toFixed(2)}/mo
              </p>
              <div className="text-[11px] text-gray-500">
                Hourly variance: {(costData.hourly_net_delta ?? costData.monthly_net_delta / 730) >= 0 ? '+' : ''}${(costData.hourly_net_delta ?? costData.monthly_net_delta / 730).toFixed(4)}/hr
              </div>
            </div>

            <div className="atlas-card p-4 space-y-1">
              <div className="flex items-center justify-between text-xs text-gray-400">
                <span>Pricing Source</span>
                <Info className="w-4 h-4 text-gray-500" />
              </div>
              <p className="text-sm font-semibold text-gray-200 mt-1 line-clamp-1" data-testid="summary-pricing-source">
                {costData.pricing_source || 'AWS US-East-1 Reference Estimates'}
              </p>
              <div className="text-[11px] text-gray-500 flex items-center gap-1.5 flex-wrap">
                <span
                  className={cn(
                    'px-1.5 py-0.5 rounded border font-mono text-[10px]',
                    costData.pricing_mode?.includes('AWS PRICING API')
                      ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20'
                      : 'bg-amber-500/10 text-amber-300 border-amber-500/20'
                  )}
                  data-testid="cost-pricing-mode-badge"
                >
                  {costData.pricing_mode?.includes('AWS PRICING API')
                    ? 'LIVE'
                    : 'STATIC ESTIMATE'}
                </span>
                <span className="text-[10px] font-mono text-gray-400">
                  {costData.pricing_mode || 'STATIC CATALOG ESTIMATE'}
                </span>
                <span>{costData.change_title || 'Active plan'}</span>
              </div>
            </div>
          </div>

          {/* Optional Actual AWS Billing Panel */}
          <div className="atlas-card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs" data-testid="actual-billing-panel">
            <div>
              <span className="font-semibold text-white block">Actual AWS Cost Explorer Billing (Last 30 Days)</span>
              <span className="text-[11px] text-gray-400">
                {isLoadingBilling
                  ? 'Querying AWS Cost Explorer status...'
                  : isErrorBilling
                  ? `Cost Explorer query failed: ${getApiErrorMessage(billingError, 'Unable to reach Cost Explorer endpoint.')}`
                  : actualBilling?.available
                  ? `Period ${actualBilling.period_start} to ${actualBilling.period_end} · Total: $${actualBilling.total_usd?.toFixed(2)}`
                  : actualBilling?.reason || 'Connect a read-only AWS STS role in Infrastructure -> AWS Connection to view actual Cost Explorer spend.'}
              </span>
            </div>
            <div className="flex items-center gap-2 self-start sm:self-center">
              {isErrorBilling && (
                <button
                  type="button"
                  onClick={() => refetchBilling()}
                  className="btn-secondary text-[11px] py-1 px-2.5 flex items-center gap-1"
                >
                  <RefreshCw className="w-3 h-3" /> Retry
                </button>
              )}
              <span className={cn(
                'text-[10px] font-mono px-2.5 py-1 rounded border',
                isErrorBilling
                  ? 'bg-red-500/10 text-red-300 border-red-500/20'
                  : actualBilling?.available
                  ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20'
                  : 'bg-gray-800 text-gray-400 border-gray-700'
              )}>
                {isLoadingBilling
                  ? 'CHECKING'
                  : isErrorBilling
                  ? 'UNAVAILABLE'
                  : actualBilling?.pricing_mode || 'NOT CONNECTED'}
              </span>
            </div>
          </div>

          {/* Anomaly Alerts */}
          <div className="atlas-card p-5 space-y-3" data-testid="cost-anomalies-section">
            <div className="flex items-center justify-between pb-2 border-b border-gray-800">
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-400" />
                Cost Anomaly Detection
              </h2>
              <span className="text-[11px] text-gray-500">Threshold: $500 delta / Full deletion</span>
            </div>

            {costData.anomalies?.length > 0 ? (
              <div className="space-y-2.5" data-testid="anomalies-list">
                {costData.anomalies.map((anomaly, idx) => {
                  const isSpike = anomaly.toLowerCase().includes('spike') || anomaly.toLowerCase().includes('increase')
                  const isDeletion = anomaly.toLowerCase().includes('deletion')
                  return (
                    <div
                      key={idx}
                      className={cn('p-3.5 rounded-lg border text-xs flex items-start gap-3', {
                        'bg-red-500/10 border-red-500/20 text-red-300': isSpike,
                        'bg-amber-500/10 border-amber-500/20 text-amber-300': isDeletion,
                        'bg-gray-900 border-gray-800 text-gray-300': !isSpike && !isDeletion,
                      })}
                      data-testid={`anomaly-item-${idx}`}
                    >
                      {isSpike ? (
                        <ShieldAlert className="w-4 h-4 text-red-400 flex-shrink-0 mt-0.5" />
                      ) : (
                        <AlertTriangle className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" />
                      )}
                      <div className="flex-1">
                        <div className="flex items-center gap-2 mb-0.5">
                          <span
                            className={cn('text-[10px] font-mono px-1.5 py-0.5 rounded uppercase font-semibold', {
                              'bg-red-500/20 text-red-400': isSpike,
                              'bg-amber-500/20 text-amber-400': isDeletion,
                              'bg-gray-800 text-gray-400': !isSpike && !isDeletion,
                            })}
                          >
                            {isSpike ? 'COST SPIKE' : isDeletion ? 'COMPLETE DELETION' : 'ANOMALY'}
                          </span>
                        </div>
                        <p className="leading-relaxed">{anomaly}</p>
                      </div>
                    </div>
                  )
                })}
              </div>
            ) : (
              <div
                className="flex items-center gap-2.5 p-3 rounded-lg bg-emerald-500/5 border border-emerald-500/10 text-xs text-emerald-300"
                data-testid="no-anomalies-banner"
              >
                <CheckCircle2 className="w-4 h-4 text-emerald-400 flex-shrink-0" />
                <span>No cost anomalies detected. Expenditure trends remain within expected parameters.</span>
              </div>
            )}
          </div>

          {/* Right-Sizing Recommendations */}
          <div className="atlas-card p-5 space-y-3" data-testid="cost-recommendations-section">
            <div className="flex items-center justify-between pb-2 border-b border-gray-800">
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <TrendingUp className="w-4 h-4 text-indigo-400" />
                Right-Sizing &amp; Efficiency Observations
              </h2>
              <span className="text-[11px] text-gray-500">Heuristic Sizing Rules (Not guaranteed savings)</span>
            </div>

            {costData.rightsizing_recommendations?.length > 0 ? (
              <div className="space-y-2.5" data-testid="recommendations-list">
                {costData.rightsizing_recommendations.map((rec, idx) => (
                  <div
                    key={idx}
                    className="p-3.5 rounded-lg bg-indigo-500/5 border border-indigo-500/20 text-xs text-indigo-300 flex items-start gap-3"
                    data-testid={`recommendation-item-${idx}`}
                  >
                    <Info className="w-4 h-4 text-indigo-400 flex-shrink-0 mt-0.5" />
                    <div>
                      <span className="font-semibold text-indigo-300">Right-Sizing Notice: </span>
                      <span className="text-gray-300 leading-relaxed">{rec}</span>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div
                className="flex items-center gap-2.5 p-3 rounded-lg bg-gray-900 border border-gray-800 text-xs text-gray-400"
                data-testid="no-recommendations-banner"
              >
                <CheckCircle2 className="w-4 h-4 text-gray-500 flex-shrink-0" />
                <span>All provisioned instance tiers match baseline efficiency thresholds. No right-sizing adjustments flagged.</span>
              </div>
            )}
          </div>

          {/* Resource Cost Breakdown Table */}
          <div className="atlas-card p-5 space-y-4" data-testid="cost-breakdown-section">
            <div className="flex items-center justify-between pb-2 border-b border-gray-800">
              <div>
                <h2 className="text-sm font-semibold text-white">Resource Cost Variance Breakdown</h2>
                <p className="text-xs text-gray-500 mt-0.5">
                  Line-item monthly &amp; hourly cost estimates derived from parsed Terraform changes
                </p>
              </div>
              <span className="text-xs text-gray-400">
                {costData.breakdown?.length || 0} evaluated resources
              </span>
            </div>

            {!costData.breakdown || costData.breakdown.length === 0 ? (
              <div className="text-center py-8 text-gray-500 text-xs" data-testid="empty-breakdown-notice">
                No resource cost breakdowns recorded. Submit or analyze a Terraform plan to view pre-deployment cost intelligence.
              </div>
            ) : (
              <div className="overflow-x-auto" data-testid="cost-breakdown-table">
                <table className="w-full text-left text-xs">
                  <thead className="text-[11px] uppercase tracking-wider text-gray-500 border-b border-gray-800">
                    <tr>
                      <th className="py-2.5 px-3">Resource Address</th>
                      <th className="py-2.5 px-3">Type</th>
                      <th className="py-2.5 px-3">Action</th>
                      <th className="py-2.5 px-3">Monthly Cost</th>
                      <th className="py-2.5 px-3">Monthly Delta</th>
                      <th className="py-2.5 px-3">Notes &amp; Disclosures</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-800/50">
                    {costData.breakdown.map((item, idx) => {
                      const Icon = getResourceIcon(item.resource_type)
                      const isUnpriced = item.rate_known === false
                      return (
                        <tr key={idx} className="hover:bg-gray-800/30 transition-colors" data-testid={`cost-row-${idx}`}>
                          <td className="py-3 px-3 font-mono text-gray-200 flex items-center gap-2">
                            <Icon className="w-3.5 h-3.5 text-gray-500 flex-shrink-0" />
                            <span className="truncate max-w-xs" title={item.address}>{item.address}</span>
                          </td>
                          <td className="py-3 px-3 font-mono text-[11px] text-gray-400">
                            {item.resource_type}
                          </td>
                          <td className="py-3 px-3">
                            <span
                              className={cn('text-[10px] font-mono px-1.5 py-0.5 rounded uppercase font-semibold', {
                                'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20': item.action === 'create',
                                'bg-red-500/10 text-red-400 border border-red-500/20': item.action === 'delete',
                                'bg-blue-500/10 text-blue-400 border border-blue-500/20': item.action === 'update',
                                'bg-orange-500/10 text-orange-400 border border-orange-500/20': item.action === 'replace',
                                'bg-gray-800 text-gray-400': item.action === 'no-op',
                              })}
                            >
                              {item.action}
                            </span>
                          </td>
                          <td className="py-3 px-3 font-medium text-white">
                            {isUnpriced || item.price_status === 'UNKNOWN' ? (
                              <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-300 border border-amber-500/20">
                                UNKNOWN
                              </span>
                            ) : (
                              `$${item.monthly_cost.toFixed(2)}/mo`
                            )}
                          </td>
                          <td className="py-3 px-3 font-semibold">
                            <span
                              className={cn({
                                'text-red-400': item.monthly_delta > 0,
                                'text-emerald-400': item.monthly_delta < 0,
                                'text-gray-400': item.monthly_delta === 0,
                              })}
                            >
                              {item.monthly_delta > 0 ? '+' : ''}${item.monthly_delta.toFixed(2)}/mo
                            </span>
                          </td>
                          <td className="py-3 px-3 text-gray-400 text-[11px]">
                            {item.notes || '—'}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
