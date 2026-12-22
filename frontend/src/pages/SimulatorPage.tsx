import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Sliders,
  Play,
  Loader2,
  AlertTriangle,
  Info,
  CheckCircle2,
  RefreshCw,
  TrendingUp,
  Shield,
  DollarSign,
  ArrowRight,
  Server,
  Layers,
} from 'lucide-react'
import { simulationsApi, changesApi } from '@/services/api'
import { ModuleGuide } from '@/components/common/ModuleGuide'
import { cn, timeAgo, getApiErrorMessage } from '@/utils'
import type { SimulationScenarioItem } from '@/types'

const INSTANCE_OPTIONS = [
  { value: 't3.nano', label: 't3.nano — 2 vCPU, 0.5 GB ($3.80/mo)' },
  { value: 't3.micro', label: 't3.micro — 2 vCPU, 1 GB ($7.59/mo)' },
  { value: 't3.small', label: 't3.small — 2 vCPU, 2 GB ($15.18/mo)' },
  { value: 't3.medium', label: 't3.medium — 2 vCPU, 4 GB ($30.37/mo)' },
  { value: 't3.large', label: 't3.large — 2 vCPU, 8 GB ($60.74/mo)' },
  { value: 't3.xlarge', label: 't3.xlarge — 4 vCPU, 16 GB ($121.47/mo)' },
  { value: 'c6i.large', label: 'c6i.large — 2 vCPU, 4 GB ($62.05/mo)' },
  { value: 'c6i.xlarge', label: 'c6i.xlarge — 4 vCPU, 8 GB ($124.10/mo)' },
  { value: 'm6i.large', label: 'm6i.large — 2 vCPU, 8 GB ($70.08/mo)' },
  { value: 'm6i.xlarge', label: 'm6i.xlarge — 4 vCPU, 16 GB ($140.16/mo)' },
  { value: 'db.t3.medium', label: 'db.t3.medium — RDS 2 vCPU, 4 GB ($49.64/mo)' },
  { value: 'db.m5.large', label: 'db.m5.large — RDS 2 vCPU, 8 GB ($128.48/mo)' },
  { value: 'db.m5.xlarge', label: 'db.m5.xlarge — RDS 4 vCPU, 16 GB ($256.96/mo)' },
]

const SCENARIO_PRESETS = [
  {
    name: 'Production Compute Scale-Out',
    desc: 'Upgrade from 2x t3.medium to 4x c6i.xlarge across Multi-AZ for high throughput.',
    baseType: 't3.medium',
    baseCount: 2,
    altType: 'c6i.xlarge',
    altCount: 4,
    multiAz: true,
  },
  {
    name: 'Database High-Availability Switch',
    desc: 'Convert single DB instance to a dual Multi-AZ redundant deployment.',
    baseType: 'db.m5.large',
    baseCount: 1,
    altType: 'db.m5.large',
    altCount: 2,
    multiAz: true,
  },
  {
    name: 'Compute Sizing Cost Optimization',
    desc: 'Right-size oversized compute instances back to balanced general-purpose nodes.',
    baseType: 'c6i.xlarge',
    baseCount: 4,
    altType: 't3.xlarge',
    altCount: 4,
    multiAz: false,
  },
]

interface SimulationComparisonResult {
  baseline: {
    instance_type: string
    instance_count: number
    monthly_cost_usd: number
  }
  alternative: {
    instance_type: string
    instance_count: number
    multi_az: boolean
    monthly_cost_usd: number
  }
  cost_difference_monthly: number
  cost_percent_change: number
  availability_improvement_score: number
  recommendation: string
  modeled_assumptions: string[]
  risk_changes?: string[]
}

export function SimulatorPage() {
  const queryClient = useQueryClient()
  const [searchParams] = useSearchParams()

  // Form State
  const [scenarioName, setScenarioName] = useState('Compute Permutation Analysis')
  const [selectedChangeId, setSelectedChangeId] = useState<string>(searchParams.get('changeId') || '')

  useEffect(() => {
    const cid = searchParams.get('changeId')
    if (cid) setSelectedChangeId(cid)
  }, [searchParams])
  const [baselineType, setBaselineType] = useState('t3.medium')
  const [baselineCount, setBaselineCount] = useState<number>(2)
  const [altType, setAltType] = useState('c6i.xlarge')
  const [altCount, setAltCount] = useState<number>(4)
  const [multiAz, setMultiAz] = useState(true)

  // Execution state
  const [isSimulating, setIsSimulating] = useState(false)
  const [simError, setSimError] = useState<string | null>(null)
  const [currentResult, setCurrentResult] = useState<SimulationComparisonResult | null>(null)

  // Fetch Change Requests for optional association
  const {
    data: changes,
    isError: isErrorChanges,
    error: changesError,
  } = useQuery({
    queryKey: ['changes'],
    queryFn: changesApi.list,
    retry: false,
  })

  // Fetch Simulation History
  const {
    data: history,
    isLoading: isLoadingHistory,
    isError: isErrorHistory,
    error: historyError,
    refetch: refetchHistory,
    isFetching: isFetchingHistory,
  } = useQuery<SimulationScenarioItem[]>({
    queryKey: ['simulations-history'],
    queryFn: simulationsApi.getHistory,
    retry: false,
  })

  const applyPreset = (preset: typeof SCENARIO_PRESETS[0]) => {
    setScenarioName(preset.name)
    setBaselineType(preset.baseType)
    setBaselineCount(preset.baseCount)
    setAltType(preset.altType)
    setAltCount(preset.altCount)
    setMultiAz(preset.multiAz)
    setSimError(null)
  }

  const handleRunSimulation = async (e: React.FormEvent) => {
    e.preventDefault()
    if (isSimulating) return

    setIsSimulating(true)
    setSimError(null)

    const payload = {
      name: scenarioName.trim() || 'Counterfactual Permutation',
      change_request_id: selectedChangeId || undefined,
      baseline_instance_type: baselineType,
      baseline_count: Math.max(1, Math.min(100, Number(baselineCount) || 1)),
      alternative_instance_type: altType,
      alternative_count: Math.max(1, Math.min(100, Number(altCount) || 1)),
      multi_az: multiAz,
      persist: true,
    }

    try {
      const data = (await simulationsApi.compare(payload)) as SimulationComparisonResult
      setCurrentResult(data)
      await queryClient.invalidateQueries({ queryKey: ['simulations-history'] })
    } catch (err: any) {
      const msg = err.response?.data?.detail || err.message || 'Counterfactual simulation failed'
      setSimError(msg)
    } finally {
      setIsSimulating(false)
    }
  }

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* ── Page Header ────────────────────────────────────────────────────── */}
      <div className="flex items-center justify-between">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-bold text-white">Counterfactual Scenario Simulator</h1>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
              Module 04
            </span>
          </div>
          <p className="text-xs text-gray-500 mt-1">
            Model infrastructure sizing, monthly cost deltas, and resilience profiles prior to committing changes.
          </p>
        </div>
      </div>

      <ModuleGuide
        moduleLabel="Counterfactual Scenario Simulator"
        basis="simulated"
        what="Compares your current baseline configuration against a proposed alternative architecture across cost and modeled resilience."
        why="Helps you decide whether upgrading instances or enabling Multi-AZ justifies its monthly cost before editing Terraform."
        how="Pick a quick preset or customize counts/Multi-AZ below, optionally link a Change Request, and run the simulation."
      />

      {/* ── Mathematical Disclosures Banner ─────────────────────────────────── */}
      <div
        className="p-4 rounded-lg bg-indigo-500/5 border border-indigo-500/20 text-xs text-gray-400 space-y-2"
        data-testid="simulation-disclosure-banner"
      >
        <div className="flex items-center gap-2 text-indigo-300 font-semibold">
          <Info className="w-4 h-4 text-indigo-400 flex-shrink-0" />
          <span>Counterfactual Mathematical Modeling & Disclosures</span>
        </div>
        <ul className="list-disc list-inside space-y-1 text-gray-400 pl-1 leading-relaxed">
          <li>
            <strong className="text-gray-300">Static Pricing Basis:</strong> Monthly cost estimates are calculated from
            standard AWS US-East-1 on-demand rates assuming 730 operational hours per month.
          </li>
          <li>
            <strong className="text-gray-300">Heuristic Resilience Score:</strong> Availability improvement (+25%
            horizontal scale, +35% Multi-AZ isolation, +15% modern compute tier) is a rule-based architectural model,
            not measured live availability or SLA guarantees.
          </li>
          <li>
            <strong className="text-gray-300">Simulation Boundary:</strong> Outcomes are synthetic mathematical
            permutations. This simulator models compute sizing and redundancy trade-offs; it does not recalculate
            topological blast radius or change request risk scores.
          </li>
        </ul>
      </div>

      {/* ── Scenario Presets ────────────────────────────────────────────────── */}
      <div className="space-y-2">
        <span className="text-xs font-semibold text-gray-400 uppercase tracking-wider">Quick Scenario Presets</span>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {SCENARIO_PRESETS.map((preset) => (
            <div
              key={preset.name}
              onClick={() => applyPreset(preset)}
              className="atlas-card-hover p-3.5 cursor-pointer rounded-lg border border-gray-800 bg-gray-900/60 hover:border-indigo-500/30 transition-all"
            >
              <div className="flex items-center justify-between mb-1">
                <span className="text-xs font-bold text-white">{preset.name}</span>
                <span className="text-[10px] text-indigo-400 font-medium">Load Preset</span>
              </div>
              <p className="text-[11px] text-gray-500 line-clamp-2 leading-relaxed">{preset.desc}</p>
            </div>
          ))}
        </div>
      </div>

      {/* ── Configuration Form ──────────────────────────────────────────────── */}
      <form onSubmit={handleRunSimulation} className="atlas-card p-5 space-y-5" data-testid="simulation-form">
        <div className="flex items-center justify-between pb-3 border-b border-gray-800">
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <Sliders className="w-4 h-4 text-indigo-400" />
            Infrastructure Permutation Parameters
          </h2>
          <span className="text-[11px] text-gray-500">Baseline vs. Alternative Specification</span>
        </div>

        {/* Scenario Metadata */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1">Scenario Name</label>
            <input
              type="text"
              value={scenarioName}
              onChange={(e) => setScenarioName(e.target.value)}
              className="w-full bg-gray-950 border border-gray-800 rounded px-3 py-2 text-xs text-white placeholder-gray-600 focus:outline-none focus:border-indigo-500"
              placeholder="e.g. Cluster Ingress Scale-Out"
              data-testid="input-scenario-name"
              required
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1">
              Associated Change Request <span className="text-gray-600">(Optional)</span>
            </label>
            <select
              value={selectedChangeId}
              onChange={(e) => setSelectedChangeId(e.target.value)}
              className="w-full bg-gray-950 border border-gray-800 rounded px-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
              data-testid="select-change-request"
            >
              <option value="">None (Independent Permutation)</option>
              {changes?.map((ch) => (
                <option key={ch.id} value={ch.id}>
                  {ch.title} ({ch.status.toUpperCase()})
                </option>
              ))}
            </select>
            {isErrorChanges && (
              <p className="text-[11px] text-amber-300 mt-1">
                Could not load Change Requests: {getApiErrorMessage(changesError, 'Unavailable')}
              </p>
            )}
          </div>
        </div>

        {/* Side-by-side Configuration Cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Baseline Configuration Card */}
          <div className="p-4 rounded-lg bg-gray-950/70 border border-gray-800 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-gray-300 flex items-center gap-1.5">
                <Server className="w-3.5 h-3.5 text-gray-500" />
                Baseline Topology (Current State)
              </span>
              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-gray-800 text-gray-400">BASELINE</span>
            </div>

            <div>
              <label className="block text-[11px] text-gray-400 mb-1">Instance / Sizing Tier</label>
              <select
                value={baselineType}
                onChange={(e) => setBaselineType(e.target.value)}
                className="w-full bg-gray-900 border border-gray-800 rounded px-2.5 py-1.5 text-xs text-white focus:outline-none focus:border-indigo-500"
                data-testid="select-baseline-type"
              >
                {INSTANCE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] text-gray-400 mb-1">Instance Count (1–100)</label>
              <input
                type="number"
                min={1}
                max={100}
                value={baselineCount}
                onChange={(e) => setBaselineCount(Math.max(1, parseInt(e.target.value, 10) || 1))}
                className="w-full bg-gray-900 border border-gray-800 rounded px-2.5 py-1.5 text-xs text-white focus:outline-none focus:border-indigo-500"
                data-testid="input-baseline-count"
                required
              />
            </div>
          </div>

          {/* Alternative Configuration Card */}
          <div className="p-4 rounded-lg bg-gray-950/70 border border-indigo-500/20 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-indigo-300 flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-indigo-400" />
                Counterfactual Permutation (Proposed Alternative)
              </span>
              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-indigo-500/10 text-indigo-400 border border-indigo-500/30">
                PROPOSED
              </span>
            </div>

            <div>
              <label className="block text-[11px] text-gray-400 mb-1">Instance / Sizing Tier</label>
              <select
                value={altType}
                onChange={(e) => setAltType(e.target.value)}
                className="w-full bg-gray-900 border border-gray-800 rounded px-2.5 py-1.5 text-xs text-white focus:outline-none focus:border-indigo-500"
                data-testid="select-alt-type"
              >
                {INSTANCE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] text-gray-400 mb-1">Instance Count (1–100)</label>
              <input
                type="number"
                min={1}
                max={100}
                value={altCount}
                onChange={(e) => setAltCount(Math.max(1, parseInt(e.target.value, 10) || 1))}
                className="w-full bg-gray-900 border border-gray-800 rounded px-2.5 py-1.5 text-xs text-white focus:outline-none focus:border-indigo-500"
                data-testid="input-alt-count"
                required
              />
            </div>

            <div className="flex items-center gap-2 pt-1">
              <input
                id="multi-az-toggle"
                type="checkbox"
                checked={multiAz}
                onChange={(e) => setMultiAz(e.target.checked)}
                className="rounded border-gray-800 bg-gray-900 text-indigo-600 focus:ring-0 cursor-pointer"
                data-testid="checkbox-multi-az"
              />
              <label htmlFor="multi-az-toggle" className="text-xs text-gray-300 cursor-pointer">
                Enable Multi-AZ High-Availability (+15% cross-AZ transfer buffer)
              </label>
            </div>
          </div>
        </div>

        {/* Error Display */}
        {simError && (
          <div
            className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-xs text-red-400 flex items-start gap-2"
            data-testid="simulation-error"
          >
            <AlertTriangle className="w-4 h-4 text-red-400 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-medium">Simulation Failed</p>
              <p className="text-[11px] text-red-400/80 mt-0.5">{simError}</p>
            </div>
          </div>
        )}

        {/* Submit Action */}
        <div className="pt-2">
          <button
            type="submit"
            disabled={isSimulating}
            className="btn-primary w-full md:w-auto text-xs flex items-center justify-center gap-2 px-6 py-2.5"
            data-testid="btn-run-simulation"
          >
            {isSimulating ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Calculating Trade-Off Permutation...
              </>
            ) : (
              <>
                <Play className="w-4 h-4 fill-white" />
                Run Counterfactual Simulation
              </>
            )}
          </button>
        </div>
      </form>

      {/* ── Results Section ─────────────────────────────────────────────────── */}
      {currentResult && (
        <div className="atlas-card p-5 space-y-4 border-indigo-500/30" data-testid="simulation-results">
          <div className="flex items-center justify-between pb-3 border-b border-gray-800">
            <h3 className="text-sm font-bold text-emerald-400 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-400" />
              Counterfactual Trade-Off Results
            </h3>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              SIMULATED ESTIMATE
            </span>
          </div>

          {/* Recommendation Banner */}
          <div
            className="p-3.5 rounded-lg bg-gray-900 border border-gray-800 text-xs text-gray-200"
            data-testid="simulation-recommendation"
          >
            <span className="font-semibold text-indigo-400">Architectural Recommendation: </span>
            {currentResult.recommendation}
          </div>

          {/* 3 Metric Cards */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="p-4 rounded-lg bg-gray-950 border border-gray-800">
              <div className="flex items-center justify-between text-xs text-gray-400 mb-1">
                <span>Monthly Cost Delta</span>
                <DollarSign className="w-3.5 h-3.5 text-gray-500" />
              </div>
              <p
                className={cn('text-xl font-bold mt-1', {
                  'text-red-400': currentResult.cost_difference_monthly > 0,
                  'text-emerald-400': currentResult.cost_difference_monthly < 0,
                  'text-gray-300': currentResult.cost_difference_monthly === 0,
                })}
                data-testid="result-cost-delta"
              >
                {currentResult.cost_difference_monthly > 0 ? '+' : ''}${currentResult.cost_difference_monthly.toFixed(2)}/mo
              </p>
              <span className="text-[11px] text-gray-500">
                {currentResult.cost_percent_change > 0 ? '+' : ''}
                {currentResult.cost_percent_change.toFixed(1)}% vs baseline
              </span>
            </div>

            <div className="p-4 rounded-lg bg-gray-950 border border-gray-800">
              <div className="flex items-center justify-between text-xs text-gray-400 mb-1">
                <span>Resilience Improvement</span>
                <Shield className="w-3.5 h-3.5 text-gray-500" />
              </div>
              <p className="text-xl font-bold text-emerald-400 mt-1" data-testid="result-resilience-score">
                +{currentResult.availability_improvement_score.toFixed(0)}%
              </p>
              <span className="text-[11px] text-gray-500">Heuristic architectural score</span>
            </div>

            <div className="p-4 rounded-lg bg-gray-950 border border-gray-800">
              <div className="flex items-center justify-between text-xs text-gray-400 mb-1">
                <span>Proposed Total Cost</span>
                <TrendingUp className="w-3.5 h-3.5 text-gray-500" />
              </div>
              <p className="text-xl font-bold text-white mt-1" data-testid="result-alt-cost">
                ${currentResult.alternative.monthly_cost_usd.toFixed(2)}/mo
              </p>
              <span className="text-[11px] text-gray-500">
                Baseline: ${currentResult.baseline.monthly_cost_usd.toFixed(2)}/mo
              </span>
            </div>
          </div>

          {/* Configuration Comparison Summary */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs pt-1">
            <div className="p-3 bg-gray-950/60 rounded border border-gray-800/80">
              <span className="text-[11px] font-semibold text-gray-400 block mb-1">Baseline Sizing</span>
              <p className="text-gray-200">
                {currentResult.baseline.instance_count}x <span className="font-mono">{currentResult.baseline.instance_type}</span>
              </p>
              <p className="text-[11px] text-gray-500 mt-0.5">
                ${currentResult.baseline.monthly_cost_usd.toFixed(2)} / month
              </p>
            </div>
            <div className="p-3 bg-gray-950/60 rounded border border-gray-800/80">
              <span className="text-[11px] font-semibold text-indigo-400 block mb-1">Alternative Sizing</span>
              <p className="text-gray-200">
                {currentResult.alternative.instance_count}x <span className="font-mono">{currentResult.alternative.instance_type}</span>
                {currentResult.alternative.multi_az && (
                  <span className="ml-2 text-[10px] px-1.5 py-0.5 rounded bg-indigo-500/10 text-indigo-400 border border-indigo-500/20 font-mono">
                    MULTI-AZ
                  </span>
                )}
              </p>
              <p className="text-[11px] text-gray-500 mt-0.5">
                ${currentResult.alternative.monthly_cost_usd.toFixed(2)} / month
              </p>
            </div>
          </div>

          {/* Modeled Assumptions & Risk Trade-offs */}
          {currentResult.risk_changes && currentResult.risk_changes.length > 0 && (
            <div className="pt-2 border-t border-gray-800">
              <span className="text-[11px] font-semibold text-indigo-400 uppercase tracking-wider block mb-1.5">
                Architectural Risk Trade-Offs
              </span>
              <ul className="space-y-1 text-xs text-gray-300 list-disc list-inside">
                {currentResult.risk_changes.map((rc, idx) => (
                  <li key={idx}>{rc}</li>
                ))}
              </ul>
            </div>
          )}

          {currentResult.modeled_assumptions?.length > 0 && (
            <div className="pt-2 border-t border-gray-800">
              <span className="text-[11px] font-semibold text-gray-500 uppercase tracking-wider block mb-1.5">
                Assumptions & Constraints
              </span>
              <ul className="space-y-1 text-xs text-gray-500 list-disc list-inside">
                {currentResult.modeled_assumptions.map((assump, idx) => (
                  <li key={idx}>{assump}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* ── Simulation Execution History ────────────────────────────────────── */}
      <div className="atlas-card p-5 space-y-4" data-testid="simulation-history">
        <div className="flex items-center justify-between pb-3 border-b border-gray-800">
          <div>
            <h3 className="text-sm font-semibold text-white">Scenario Execution History</h3>
            <p className="text-xs text-gray-500 mt-0.5">
              Auditable log of persisted counterfactual infrastructure comparisons
            </p>
          </div>
          <button
            type="button"
            id="btn-refresh-history"
            data-testid="btn-refresh-history"
            onClick={() => refetchHistory()}
            disabled={isFetchingHistory}
            className="btn-secondary text-xs flex items-center gap-1.5 py-1.5"
          >
            <RefreshCw className={cn('w-3.5 h-3.5', { 'animate-spin': isFetchingHistory })} />
            Refresh History
          </button>
        </div>

        {isLoadingHistory ? (
          <div className="space-y-2">
            {[...Array(3)].map((_, i) => (
              <div key={i} className="skeleton h-12 rounded" />
            ))}
          </div>
        ) : isErrorHistory ? (
          <div className="p-4 rounded-lg bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center justify-between gap-2" data-testid="simulation-history-error">
            <span>Failed to load simulation history: {getApiErrorMessage(historyError, 'History request failed.')}</span>
            <button type="button" onClick={() => refetchHistory()} className="btn-secondary text-[11px] py-1 px-2.5">
              Retry
            </button>
          </div>
        ) : !history?.length ? (
          <div className="text-center py-8 text-gray-500 text-xs" data-testid="empty-history-notice">
            No scenario simulations recorded yet. Run a permutation above to evaluate infrastructure trade-offs.
          </div>
        ) : (
          <div className="overflow-x-auto" data-testid="simulation-history-list">
            <table className="w-full text-left text-xs">
              <thead className="text-[11px] uppercase tracking-wider text-gray-500 border-b border-gray-800">
                <tr>
                  <th className="py-2.5 px-3">Scenario Name</th>
                  <th className="py-2.5 px-3">Permutation</th>
                  <th className="py-2.5 px-3">Cost Delta</th>
                  <th className="py-2.5 px-3">Resilience Gain</th>
                  <th className="py-2.5 px-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800/50">
                {history.map((item) => {
                  const res = item.comparison_result as any
                  const costDelta = res?.cost_difference_monthly
                  const availScore = res?.availability_improvement_score
                  const baseConfig = res?.baseline
                  const altConfig = res?.alternative

                  return (
                    <tr key={item.id} className="hover:bg-gray-800/30 transition-colors">
                      <td className="py-3 px-3">
                        <span className="font-medium text-white">{item.name}</span>
                        {item.description && (
                          <p className="text-[11px] text-gray-500 truncate max-w-xs">{item.description}</p>
                        )}
                      </td>
                      <td className="py-3 px-3 font-mono text-[11px] text-gray-300">
                        {baseConfig ? (
                          <span className="flex items-center gap-1.5">
                            <span>
                              {baseConfig.instance_count}x {baseConfig.instance_type}
                            </span>
                            <ArrowRight className="w-3 h-3 text-gray-500" />
                            <span className="text-indigo-300">
                              {altConfig?.instance_count}x {altConfig?.instance_type}
                              {altConfig?.multi_az && ' (Multi-AZ)'}
                            </span>
                          </span>
                        ) : (
                          'N/A'
                        )}
                      </td>
                      <td className="py-3 px-3">
                        {typeof costDelta === 'number' ? (
                          <span
                            className={cn('font-semibold', {
                              'text-red-400': costDelta > 0,
                              'text-emerald-400': costDelta < 0,
                              'text-gray-300': costDelta === 0,
                            })}
                          >
                            {costDelta > 0 ? '+' : ''}${costDelta.toFixed(2)}/mo
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-3 px-3">
                        {typeof availScore === 'number' ? (
                          <span className="px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 font-medium">
                            +{availScore.toFixed(0)}%
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-3 px-3 text-gray-500">{timeAgo(item.created_at)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
