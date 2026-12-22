import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  Zap,
  Play,
  AlertOctagon,
  CheckCircle2,
  XCircle,
  Clock,
  ShieldAlert,
  Loader2,
  RefreshCw,
  AlertTriangle,
  Activity,
  Container,
  Target,
  Plus,
} from 'lucide-react'
import { changesApi, chaosApi } from '@/services/api'
import { useAuthStore } from '@/app/store'
import { TermTooltip } from '@/components/common/TermTooltip'
import { ModuleGuide } from '@/components/common/ModuleGuide'
import { cn, timeAgo, experimentStatusConfig } from '@/utils'
import type { ChaosExperiment } from '@/types'

const EXPERIMENT_TEMPLATES = [
  {
    type: 'container_termination',
    name: 'Container Termination',
    description: 'Tests container kill recovery and load balancer health probes.',
    risk: 'Medium',
    defaultDuration: '60s',
    defaultDurationSeconds: 60,
    defaultTarget: 'mock-sandbox-pod-1',
  },
  {
    type: 'cpu_stress',
    name: 'CPU Exhaustion Stress',
    description: 'Generates CPU pressure to test autoscaling and latency thresholds.',
    risk: 'Low',
    defaultDuration: '120s',
    defaultDurationSeconds: 120,
    defaultTarget: 'mock-sandbox-pod-1',
  },
  {
    type: 'memory_pressure',
    name: 'Memory Leak / Pressure',
    description: 'Allocates memory progressively to test OOM limits and restarts.',
    risk: 'Medium',
    defaultDuration: '90s',
    defaultDurationSeconds: 90,
    defaultTarget: 'mock-sandbox-pod-1',
  },
  {
    type: 'network_latency',
    name: 'Network Latency Injection',
    description: 'Evaluates circuit breakers and timeouts under synthetic delay.',
    risk: 'High',
    defaultDuration: '180s',
    defaultDurationSeconds: 180,
    defaultTarget: 'mock-sandbox-pod-1',
  },
  {
    type: 'database_disconnection',
    name: 'Database Disconnection',
    description: 'Drops connection pools to evaluate retry backoff and failover.',
    risk: 'High',
    defaultDuration: '45s',
    defaultDurationSeconds: 45,
    defaultTarget: 'mock-sandbox-pod-1',
  },
]

interface ActiveExecutionState {
  templateType: string
  name: string
  status: 'pending' | 'running' | 'completed' | 'failed' | 'aborted'
  stageMessage?: string
  error?: string
  result?: any
}

export function ChaosPage() {
  const [searchParams] = useSearchParams()
  const { user } = useAuthStore()
  const isAdmin = user?.role === 'admin'
  const [selectedTemplate, setSelectedTemplate] = useState<string | null>(null)
  const [executionMode, setExecutionMode] = useState<'SIMULATED' | 'ISOLATED_SANDBOX'>('SIMULATED')
  const [targetResource, setTargetResource] = useState('mock-sandbox-pod-1')
  const [selectedChangeId, setSelectedChangeId] = useState(searchParams.get('changeId') || '')
  const [selectedObjectiveId, setSelectedObjectiveId] = useState('')
  const [pendingConfirmTmpl, setPendingConfirmTmpl] = useState<(typeof EXPERIMENT_TEMPLATES)[0] | null>(null)
  const [showSloForm, setShowSloForm] = useState(false)
  const [sloService, setSloService] = useState('api-gateway')
  const [sloMttd, setSloMttd] = useState(10)
  const [sloMttr, setSloMttr] = useState(30)
  const [sloAvail, setSloAvail] = useState(95)

  const [activeExecution, setActiveExecution] = useState<ActiveExecutionState | null>(null)
  const [isExecuting, setIsExecuting] = useState(false)

  const { data: sandboxStatus } = useQuery({
    queryKey: ['chaos-sandbox-status'],
    queryFn: chaosApi.sandboxStatus,
  })

  const { data: changes } = useQuery({
    queryKey: ['changes'],
    queryFn: changesApi.list,
  })

  const { data: objectives, refetch: refetchObjectives } = useQuery({
    queryKey: ['chaos-objectives'],
    queryFn: chaosApi.objectives,
  })

  useEffect(() => {
    if (executionMode === 'ISOLATED_SANDBOX' && !sandboxStatus?.available) {
      // Keep user explicitly informed rather than silently running fake Mode B
    }
  }, [executionMode, sandboxStatus])

  const {
    data: experiments,
    isLoading,
    refetch,
  } = useQuery({
    queryKey: ['chaos-experiments'],
    queryFn: () => chaosApi.experiments(),
  })

  const handleCreateObjective = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      const obj = await chaosApi.createObjective({
        service_name: sloService,
        max_mttd_seconds: Number(sloMttd),
        max_mttr_seconds: Number(sloMttr),
        min_availability_percent: Number(sloAvail),
      })
      setSelectedObjectiveId(obj.id)
      setShowSloForm(false)
      await refetchObjectives()
    } catch {
      // handled silently in form
    }
  }

  const executeExperimentWorkflow = async (tmpl: (typeof EXPERIMENT_TEMPLATES)[0]) => {
    if (isExecuting) return

    setIsExecuting(true)
    setActiveExecution({
      templateType: tmpl.type,
      name: tmpl.name,
      status: 'pending',
      stageMessage: `Staging ${executionMode} experiment in isolated lab sandbox...`,
    })

    try {
      const staged = await chaosApi.createExperiment({
        name: tmpl.name,
        experiment_type: tmpl.type,
        target_resource: targetResource.trim() || tmpl.defaultTarget,
        duration_seconds: tmpl.defaultDurationSeconds,
        execution_mode: executionMode,
        confirm_execution: true,
        change_request_id: selectedChangeId || undefined,
        objective_id: selectedObjectiveId || undefined,
        auto_execute: false,
      })

      const experimentId = (staged as any).experiment_id || staged.id

      setActiveExecution({
        templateType: tmpl.type,
        name: tmpl.name,
        status: 'running',
        stageMessage: `Executing ${executionMode} experiment for ${tmpl.name}...`,
      })

      const executed = await chaosApi.executeExperiment(experimentId, true)

      setActiveExecution({
        templateType: tmpl.type,
        name: tmpl.name,
        status: executed.status === 'failed' ? 'failed' : 'completed',
        stageMessage:
          executed.status === 'failed'
            ? 'Experiment finished with recovery objectives breached.'
            : `${executionMode} experiment completed and recovery proof recorded.`,
        result: executed,
      })

      await refetch()
    } catch (err: any) {
      const errorMsg =
        err?.response?.data?.detail || err?.message || 'Failed to execute experiment'
      setActiveExecution({
        templateType: tmpl.type,
        name: tmpl.name,
        status: 'failed',
        error: errorMsg,
        stageMessage: `Execution blocked/failed: ${errorMsg}`,
      })
    } finally {
      setIsExecuting(false)
    }
  }

  const handleTriggerClick = (tmpl: (typeof EXPERIMENT_TEMPLATES)[0]) => {
    if (executionMode === 'ISOLATED_SANDBOX') {
      setPendingConfirmTmpl(tmpl)
    } else {
      executeExperimentWorkflow(tmpl)
    }
  }

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Mode B Confirmation Dialog */}
      {pendingConfirmTmpl && (
        <div className="fixed inset-0 bg-black/70 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="atlas-card p-6 max-w-md w-full space-y-4 border-amber-500/40">
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <Container className="w-4 h-4 text-amber-400" />
              Confirm Isolated Docker Sandbox Execution
            </h3>
            <p className="text-xs text-gray-300 leading-relaxed">
              You are about to launch a disposable ATLAS-owned Docker container (<code>atlas.sandbox=true</code>, 64MB RAM, 0.25 CPU, isolated network) to run <strong>{pendingConfirmTmpl.name}</strong>. Existing host containers and production AWS resources are never touched.
            </p>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setPendingConfirmTmpl(null)}
                className="btn-secondary text-xs"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  const t = pendingConfirmTmpl
                  setPendingConfirmTmpl(null)
                  executeExperimentWorkflow(t)
                }}
                className="btn-primary text-xs"
              >
                Confirm &amp; Execute
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white flex items-center gap-2">
            <Zap className="w-5 h-5 text-amber-400" />
            Chaos Engineering Laboratory
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Recovery Proof Evaluation — <TermTooltip term="MTTD" />, <TermTooltip term="MTTR" />, and <TermTooltip term="RTO" /> / <TermTooltip term="RPO" /> with explicit Mode A vs Mode B separation.
          </p>
        </div>
        <span className="badge badge-critical flex items-center gap-1 self-start">
          <ShieldAlert className="w-3.5 h-3.5" /> Target Allowlist Enforced
        </span>
      </div>

      <ModuleGuide
        moduleLabel="Modules 05 & 06 · Chaos & Recovery Proof"
        basis="simulated_or_sandbox"
        what="Tests how fast monitoring detects a failure (MTTD) and how quickly services recover (MTTR) against your RTO/RPO goals."
        why="Claiming high availability means little unless failover and error budgets are verified prior to production rollout."
        how="Use Mode A (Simulation) anytime without Docker, or Mode B (Disposable Docker Sandbox) when Docker Desktop is running."
      />

      {/* Mode Selection & Sandbox Configuration */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="atlas-card p-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-white">Execution Mode</span>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-gray-800 text-gray-300">
              {executionMode === 'SIMULATED' ? 'MODE A · SIMULATED' : 'MODE B · DOCKER SANDBOX'}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <button
              type="button"
              onClick={() => setExecutionMode('SIMULATED')}
              className={cn(
                'p-3 rounded-lg border text-left transition-all',
                executionMode === 'SIMULATED' ? 'border-indigo-500 bg-indigo-500/10 text-white' : 'border-gray-800 bg-gray-950 text-gray-400'
              )}
              data-testid="btn-mode-simulated"
            >
              <span className="font-semibold block">Mode A: Simulation</span>
              <span className="text-[10px] text-gray-400">Deterministic model (No Docker/AWS needed)</span>
            </button>
            <button
              type="button"
              disabled={!isAdmin}
              onClick={() => isAdmin && setExecutionMode('ISOLATED_SANDBOX')}
              className={cn(
                'p-3 rounded-lg border text-left transition-all',
                !isAdmin
                  ? 'border-gray-800 bg-gray-950/50 text-gray-500 opacity-60 cursor-not-allowed'
                  : executionMode === 'ISOLATED_SANDBOX'
                  ? 'border-emerald-500 bg-emerald-500/10 text-white'
                  : 'border-gray-800 bg-gray-950 text-gray-400'
              )}
              data-testid="btn-mode-sandbox"
            >
              <span className="font-semibold block">Mode B: Local Docker Sandbox {!isAdmin && '(Admin Only)'}</span>
              <span className="text-[10px] text-gray-400">
                {!isAdmin
                  ? 'Engineers may run Mode A simulations'
                  : sandboxStatus?.available
                  ? `Docker v${sandboxStatus.docker_version} online`
                  : 'Docker daemon unavailable'}
              </span>
            </button>
          </div>
          {executionMode === 'ISOLATED_SANDBOX' && !sandboxStatus?.available && (
            <div className="p-2.5 rounded bg-red-500/10 border border-red-500/20 text-[11px] text-red-300">
              Mode B Unavailable: {sandboxStatus?.reason || 'Start Docker Desktop or switch to Mode A Simulation.'}
            </div>
          )}
        </div>

        {/* Target, Linked Change & Recovery Objective (SLO) */}
        <div className="atlas-card p-4 space-y-3 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] text-gray-400 mb-1">Sandbox Target Name</label>
              <input
                type="text"
                value={targetResource}
                onChange={(e) => setTargetResource(e.target.value)}
                className="input text-xs py-1.5"
                placeholder="mock-sandbox-pod-1"
                data-testid="input-chaos-target"
              />
            </div>
            <div>
              <label className="block text-[11px] text-gray-400 mb-1">Link to Change Request (Optional)</label>
              <select
                value={selectedChangeId}
                onChange={(e) => setSelectedChangeId(e.target.value)}
                className="input text-xs py-1.5"
                data-testid="select-chaos-change"
              >
                <option value="">None (Standalone)</option>
                {changes?.map((c) => (
                  <option key={c.id} value={c.id}>{c.title}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex items-end gap-2">
            <div className="flex-1">
              <label className="block text-[11px] text-gray-400 mb-1 flex items-center gap-1">
                <Target className="w-3 h-3 text-indigo-400" />
                Recovery Objective (SLO / RTO)
              </label>
              <select
                value={selectedObjectiveId}
                onChange={(e) => setSelectedObjectiveId(e.target.value)}
                className="input text-xs py-1.5"
                data-testid="select-recovery-objective"
              >
                <option value="">Default Baseline (Availability ≥ 95%, RTO ≤ 60s)</option>
                {objectives?.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.service_name} (MTTD ≤ {o.max_mttd_seconds}s, RTO ≤ {o.max_mttr_seconds}s, Avail ≥ {o.min_availability_percent}%)
                  </option>
                ))}
              </select>
            </div>
            {isAdmin && (
              <button
                type="button"
                onClick={() => setShowSloForm((v) => !v)}
                className="btn-secondary text-xs py-1.5 px-2.5 flex items-center gap-1"
                data-testid="btn-toggle-slo-form"
              >
                <Plus className="w-3.5 h-3.5" /> New SLO
              </button>
            )}
          </div>

          {showSloForm && (
            <form onSubmit={handleCreateObjective} className="p-3 rounded bg-gray-950 border border-gray-800 grid grid-cols-2 sm:grid-cols-5 gap-2 items-end">
              <div>
                <label className="block text-[10px] text-gray-500">Service</label>
                <input value={sloService} onChange={(e) => setSloService(e.target.value)} className="input text-xs py-1" required />
              </div>
              <div>
                <label className="block text-[10px] text-gray-500">Max MTTD (s)</label>
                <input type="number" value={sloMttd} onChange={(e) => setSloMttd(Number(e.target.value))} className="input text-xs py-1" required />
              </div>
              <div>
                <label className="block text-[10px] text-gray-500">Max RTO (s)</label>
                <input type="number" value={sloMttr} onChange={(e) => setSloMttr(Number(e.target.value))} className="input text-xs py-1" required />
              </div>
              <div>
                <label className="block text-[10px] text-gray-500">Min Avail %</label>
                <input type="number" value={sloAvail} onChange={(e) => setSloAvail(Number(e.target.value))} className="input text-xs py-1" required />
              </div>
              <button type="submit" className="btn-primary text-xs py-1.5 justify-center">Save</button>
            </form>
          )}
        </div>
      </div>

      {/* Safety Notice */}
      <div className="atlas-card p-3.5 border-amber-500/20 bg-amber-500/5 flex items-start gap-3">
        <AlertOctagon className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" />
        <div className="text-xs text-amber-200/90 leading-relaxed">
          <span className="font-semibold text-amber-300">Allowlist &amp; Boundary Guardrail:</span> Targets must match{' '}
          <code className="bg-amber-950/60 px-1 py-0.5 rounded text-amber-300 font-mono">mock-sandbox-*</code>,{' '}
          <code className="bg-amber-950/60 px-1 py-0.5 rounded text-amber-300 font-mono">atlas-isolated-test-*</code>, or{' '}
          <code className="bg-amber-950/60 px-1 py-0.5 rounded text-amber-300 font-mono">staging-*</code>. Live production AWS targets are strictly rejected.
        </div>
      </div>

      {/* Active Execution Banner */}
      {activeExecution && (
        <div
          className={cn(
            'p-4 rounded-xl border flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs transition-all shadow-md',
            activeExecution.status === 'pending'
              ? 'bg-gray-900 border-gray-700 text-gray-300'
              : activeExecution.status === 'running'
              ? 'bg-blue-950/40 border-blue-800 text-blue-200'
              : activeExecution.status === 'completed'
              ? 'bg-emerald-950/30 border-emerald-800/60 text-emerald-200'
              : 'bg-red-950/30 border-red-800/60 text-red-200'
          )}
          data-testid="active-execution-banner"
        >
          <div className="flex items-start sm:items-center gap-3">
            {activeExecution.status === 'pending' ? (
              <Clock className="w-5 h-5 text-gray-400 animate-pulse flex-shrink-0" />
            ) : activeExecution.status === 'running' ? (
              <Loader2 className="w-5 h-5 text-blue-400 animate-spin flex-shrink-0" />
            ) : activeExecution.status === 'completed' ? (
              <CheckCircle2 className="w-5 h-5 text-emerald-400 flex-shrink-0" />
            ) : (
              <AlertTriangle className="w-5 h-5 text-red-400 flex-shrink-0" />
            )}
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-semibold text-sm text-white">{activeExecution.name}</span>
                <span
                  className={cn(
                    'px-2 py-0.5 rounded text-[10px] font-bold uppercase font-mono tracking-wider',
                    activeExecution.status === 'pending'
                      ? 'bg-gray-800 text-gray-300 border border-gray-700'
                      : activeExecution.status === 'running'
                      ? 'bg-blue-900/80 text-blue-300 border border-blue-700'
                      : activeExecution.status === 'completed'
                      ? 'bg-emerald-900/80 text-emerald-300 border border-emerald-700'
                      : 'bg-red-900/80 text-red-300 border border-red-700'
                  )}
                  data-testid="execution-status-pill"
                >
                  Status: {activeExecution.status.toUpperCase()}
                </span>
                <span className="px-2 py-0.5 rounded text-[10px] bg-gray-900 border border-gray-800 text-amber-400 font-mono">
                  {activeExecution.result?.is_simulated === false ? 'ISOLATED SANDBOX MEASUREMENT' : 'Simulated Mock Measurement'}
                </span>
              </div>
              <p className="mt-1 text-gray-300 text-xs">{activeExecution.stageMessage}</p>
              {activeExecution.result && (
                <div className="flex flex-wrap items-center gap-3 mt-1.5 text-[11px] text-gray-400 font-mono">
                  <span>MTTD: {activeExecution.result.mttd_seconds}s</span>
                  <span>•</span>
                  <span>MTTR: {activeExecution.result.mttr_seconds}s</span>
                  <span>•</span>
                  <span>Availability: {activeExecution.result.availability_percent ?? 0}%</span>
                  <span>•</span>
                  <span>Failed Reqs: {activeExecution.result.failed_requests ?? 0}</span>
                  <span>•</span>
                  <span>RTO: {activeExecution.result.rto_compliant === false ? 'FAIL' : 'PASS'}</span>
                  <span>•</span>
                  <span>RPO: {activeExecution.result.rpo_compliant === false ? 'FAIL' : 'PASS'}</span>
                  <span>•</span>
                  <span>
                    SLO:{' '}
                    <strong className={activeExecution.result.objective_met ? 'text-emerald-400' : 'text-red-400'}>
                      {activeExecution.result.objective_met ? 'SATISFIED' : 'BREACHED'}
                    </strong>
                  </span>
                </div>
              )}
              {activeExecution.error && (
                <p className="mt-1.5 text-xs text-red-400 font-medium">Error Details: {activeExecution.error}</p>
              )}
            </div>
          </div>

          <button
            onClick={() => setActiveExecution(null)}
            className="text-gray-400 hover:text-gray-200 text-xs py-1 px-2.5 rounded bg-gray-900/80 border border-gray-800 self-end sm:self-center"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Experiment Catalog */}
      <div>
        <h2 className="text-sm font-semibold text-gray-200 mb-3">Experiment Catalog</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {EXPERIMENT_TEMPLATES.map((tmpl) => (
            <div
              key={tmpl.type}
              onClick={() => setSelectedTemplate(tmpl.type)}
              className={cn(
                'atlas-card-hover p-4 cursor-pointer flex flex-col justify-between transition-all',
                selectedTemplate === tmpl.type ? 'border-indigo-500 ring-1 ring-indigo-500' : ''
              )}
            >
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="text-sm font-semibold text-gray-200">{tmpl.name}</span>
                  <span
                    className={cn(
                      'badge text-[10px]',
                      tmpl.risk === 'High'
                        ? 'badge-high'
                        : tmpl.risk === 'Medium'
                        ? 'badge-medium'
                        : 'badge-low'
                    )}
                  >
                    {tmpl.risk} Risk
                  </span>
                </div>
                <p className="text-xs text-gray-400 leading-relaxed mb-4">{tmpl.description}</p>
              </div>
              <div className="flex items-center justify-between pt-3 border-t border-gray-800 text-xs">
                <span className="text-gray-500 font-mono">Default: {tmpl.defaultDuration}</span>
                <button
                  type="button"
                  disabled={isExecuting}
                  className={cn(
                    'btn-secondary py-1 px-2.5 text-xs flex items-center gap-1.5 transition-all',
                    isExecuting && activeExecution?.templateType === tmpl.type
                      ? 'text-blue-300 border-blue-500/50 bg-blue-950/40'
                      : 'text-indigo-300 hover:text-white',
                    isExecuting && activeExecution?.templateType !== tmpl.type
                      ? 'opacity-50 cursor-not-allowed'
                      : ''
                  )}
                  data-testid={`btn-run-lab-${tmpl.type}`}
                  onClick={(e) => {
                    e.stopPropagation()
                    handleTriggerClick(tmpl)
                  }}
                >
                  {isExecuting && activeExecution?.templateType === tmpl.type ? (
                    <>
                      <Loader2 className="w-3 h-3 text-blue-400 animate-spin" />
                      {activeExecution.status === 'pending' ? 'Staging...' : 'Running...'}
                    </>
                  ) : (
                    <>
                      <Play className="w-3 h-3 text-indigo-400" /> Run in Lab
                    </>
                  )}
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Experiment Run History */}
      <div className="atlas-card p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
              <Activity className="w-4 h-4 text-amber-400" />
              Experiment Execution History &amp; Recovery Proof
              {experiments && experiments.length > 0 && (
                <span className="text-xs font-normal text-gray-500 font-mono">
                  ({experiments.length} {experiments.length === 1 ? 'record' : 'records'})
                </span>
              )}
            </h2>
            <p className="text-xs text-gray-500 mt-0.5">
              Auditable log separating SIMULATED and ISOLATED SANDBOX recovery measurements
            </p>
          </div>
          <button
            onClick={() => refetch()}
            className="btn-secondary text-xs py-1.5 px-3 flex items-center gap-1.5"
            id="btn-refresh-history"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>

        {isLoading ? (
          <div className="space-y-2">
            {[...Array(3)].map((_, i) => (
              <div key={i} className="skeleton h-12 w-full rounded" />
            ))}
          </div>
        ) : !experiments || experiments.length === 0 ? (
          <div className="text-center py-8 text-gray-500 text-xs" data-testid="empty-history-notice">
            No experiments recorded yet. Select an experiment above to run a resilience validation.
          </div>
        ) : (
          <div className="divide-y divide-gray-800" data-testid="experiment-history-list">
            {experiments.map((exp: ChaosExperiment) => {
              const statusCfg = experimentStatusConfig(exp.status)
              const modeLabel = exp.is_simulated === false ? 'ISOLATED SANDBOX' : 'Simulated Mock Measurement'
              return (
                <div
                  key={exp.id}
                  className="py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs hover:bg-gray-900/30 px-2 rounded transition-colors"
                  data-testid={`history-item-${exp.id}`}
                >
                  <div className="flex items-start sm:items-center gap-3">
                    {exp.status === 'running' ? (
                      <Loader2 className="w-4 h-4 text-blue-400 animate-spin flex-shrink-0 mt-0.5 sm:mt-0" />
                    ) : exp.status === 'queued' ? (
                      <Clock className="w-4 h-4 text-gray-400 flex-shrink-0 mt-0.5 sm:mt-0" />
                    ) : exp.result === 'passed' ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-400 flex-shrink-0 mt-0.5 sm:mt-0" />
                    ) : exp.result === 'failed' || exp.status === 'failed' ? (
                      <XCircle className="w-4 h-4 text-red-400 flex-shrink-0 mt-0.5 sm:mt-0" />
                    ) : (
                      <Clock className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5 sm:mt-0" />
                    )}
                    <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <p className="font-medium text-gray-200">{exp.name}</p>
                        <span className="text-gray-400 text-[10px] font-mono bg-gray-900 border border-gray-800 px-1.5 py-0.5 rounded">
                          {exp.type}
                        </span>
                        <span className={cn(
                          'text-[10px] font-mono px-1.5 py-0.5 rounded border',
                          exp.is_simulated === false
                            ? 'bg-emerald-950/30 border-emerald-800/40 text-emerald-400'
                            : 'bg-amber-950/30 border border-amber-800/30 text-amber-400'
                        )}>
                          {modeLabel}
                        </span>
                      </div>
                      {(exp.mttd_seconds != null || exp.mttr_seconds != null) && (
                        <div className="flex items-center gap-2 mt-1 text-[11px] text-gray-500 font-mono flex-wrap">
                          {exp.mttd_seconds != null && <span>MTTD: {exp.mttd_seconds}s</span>}
                          {exp.mttr_seconds != null && (
                            <>
                              <span>•</span>
                              <span>MTTR: {exp.mttr_seconds}s</span>
                            </>
                          )}
                          {exp.availability_percent != null && (
                            <>
                              <span>•</span>
                              <span>Avail: {exp.availability_percent}%</span>
                            </>
                          )}
                          {exp.failed_requests != null && (
                            <>
                              <span>•</span>
                              <span>Failed: {exp.failed_requests} reqs</span>
                            </>
                          )}
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-3 flex-shrink-0 font-mono text-[11px]">
                    <span
                      className={cn(
                        'px-2 py-0.5 rounded font-semibold uppercase tracking-wider text-[10px]',
                        exp.status === 'queued'
                          ? 'bg-gray-800 text-gray-300'
                          : exp.status === 'running'
                          ? 'bg-blue-900/60 text-blue-300 border border-blue-700/50'
                          : exp.status === 'completed'
                          ? 'bg-emerald-950/60 text-emerald-400 border border-emerald-800/40'
                          : exp.status === 'failed'
                          ? 'bg-red-950/60 text-red-400 border border-red-800/40'
                          : 'bg-orange-950/60 text-orange-400 border border-orange-800/40'
                      )}
                    >
                      {statusCfg.label}
                    </span>
                    <span className="text-gray-500">{timeAgo(exp.created_at)}</span>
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
