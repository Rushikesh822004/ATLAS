import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Compass,
  DollarSign,
  FileText,
  GitBranch,
  Layers,
  Loader2,
  Network,
  Play,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Sparkles,
  Zap,
} from 'lucide-react'
import {
  changesApi,
  chaosApi,
  costApi,
  governanceApi,
  passportsApi,
  securityApi,
  simulationsApi,
} from '@/services/api'
import { DependencyGraphView } from '@/components/graph/DependencyGraphView'
import { useAuthStore } from '@/app/store'
import { TermTooltip } from '@/components/common/TermTooltip'
import { cn, severityBadgeClass } from '@/utils'
import type { ChangeRequestDetail, DemoScenario } from '@/types'

const STEPS = [
  { num: 1, title: 'Understand ATLAS', short: 'Concept' },
  { num: 2, title: 'Try Sample Plan', short: 'Upload' },
  { num: 3, title: 'Analyse Infrastructure', short: 'Resources' },
  { num: 4, title: 'Dependency Graph', short: 'Graph' },
  { num: 5, title: 'Risk & Security', short: 'Risks' },
  { num: 6, title: 'Compare Scenarios', short: 'Simulate' },
  { num: 7, title: 'Safe Resilience Test', short: 'Chaos' },
  { num: 8, title: 'Generate Passport', short: 'Passport' },
  { num: 9, title: 'Review Governance', short: 'Approve' },
]

export function WelcomePage() {
  const navigate = useNavigate()
  const { user } = useAuthStore()
  const isAdmin = user?.role === 'admin'
  const [mode, setMode] = useState<'welcome' | 'guided'>('welcome')
  const [step, setStep] = useState<number>(1)
  const [activeChangeId, setActiveChangeId] = useState<string | null>(null)
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>('scenario-b')
  const [busyMessage, setBusyMessage] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [simOutput, setSimOutput] = useState<any>(null)
  const [chaosOutput, setChaosOutput] = useState<any>(null)
  const [passportOutput, setPassportOutput] = useState<any>(null)

  const { data: scenariosData } = useQuery({
    queryKey: ['demo-scenarios'],
    queryFn: changesApi.scenarios,
  })

  const { data: activeChange, refetch: refetchChange } = useQuery<ChangeRequestDetail>({
    queryKey: ['guided-change', activeChangeId],
    queryFn: () => changesApi.get(activeChangeId!),
    enabled: !!activeChangeId,
  })

  const { data: costReport } = useQuery({
    queryKey: ['guided-cost', activeChangeId],
    queryFn: () => costApi.getByChangeId(activeChangeId!),
    enabled: !!activeChangeId,
  })

  const { data: secFindings } = useQuery({
    queryKey: ['guided-sec', activeChangeId],
    queryFn: () => securityApi.findings(false, activeChangeId!),
    enabled: !!activeChangeId,
  })

  const { data: eligibility, refetch: refetchEligibility } = useQuery({
    queryKey: ['guided-gov', activeChangeId],
    queryFn: () => governanceApi.checkEligibility(activeChangeId!),
    enabled: !!activeChangeId,
  })

  const scenarios: DemoScenario[] = scenariosData?.scenarios || []
  const chosenScenario = scenarios.find((s) => s.id === selectedScenarioId) || scenarios[0]

  const runSamplePlan = async () => {
    if (!chosenScenario) return
    setActionError(null)
    setBusyMessage(`Parsing ${chosenScenario.title} and building dependency graph...`)
    try {
      const created = await changesApi.create({
        title: `${chosenScenario.title} (Guided Tour)`,
        description: chosenScenario.summary,
        terraform_plan: chosenScenario.terraform_plan,
        force_reanalysis: true,
      })
      setActiveChangeId(created.id)
      setSimOutput(null)
      setChaosOutput(null)
      setPassportOutput(null)
      setStep(3)
    } catch (err: any) {
      setActionError(err?.response?.data?.detail || err.message || 'Failed to run sample plan.')
    } finally {
      setBusyMessage(null)
    }
  }

  const runQuickSim = async () => {
    setActionError(null)
    setBusyMessage('Calculating baseline vs alternative Multi-AZ cost & resilience...')
    try {
      const res = await simulationsApi.compare({
        name: 'Guided Tour Multi-AZ Comparison',
        change_request_id: activeChangeId || undefined,
        baseline_instance_type: 'db.m5.large',
        baseline_count: 1,
        alternative_instance_type: 'db.m5.large',
        alternative_count: 1,
        multi_az: true,
        persist: true,
      })
      setSimOutput(res)
    } catch (err: any) {
      setActionError(err?.response?.data?.detail || err.message || 'Simulation failed.')
    } finally {
      setBusyMessage(null)
    }
  }

  const runQuickChaos = async () => {
    setActionError(null)
    setBusyMessage('Running Mode A Simulated Chaos test on mock-sandbox-pod-1...')
    try {
      const res = await chaosApi.createExperiment({
        name: 'Guided Tour Failover Test',
        experiment_type: 'database_disconnection',
        target_resource: 'mock-sandbox-pod-1',
        duration_seconds: 30,
        execution_mode: 'SIMULATED',
        change_request_id: activeChangeId || undefined,
        auto_execute: true,
      })
      setChaosOutput(res)
    } catch (err: any) {
      setActionError(err?.response?.data?.detail || err.message || 'Chaos experiment failed.')
    } finally {
      setBusyMessage(null)
    }
  }

  const runQuickPassport = async () => {
    if (!activeChangeId) return
    setActionError(null)
    setBusyMessage('Generating canonical SHA-256 & HMAC-SHA256 Consequence Passport...')
    try {
      const res = await passportsApi.generate(activeChangeId)
      setPassportOutput(res)
      await Promise.all([refetchChange(), refetchEligibility()])
    } catch (err: any) {
      setActionError(err?.response?.data?.detail || err.message || 'Passport generation failed.')
    } finally {
      setBusyMessage(null)
    }
  }

  if (mode === 'welcome') {
    return (
      <div className="p-6 max-w-5xl mx-auto space-y-8" data-testid="welcome-screen">
        <div className="atlas-card p-8 border-indigo-500/30 bg-gradient-to-br from-gray-900 via-gray-900 to-indigo-950/30 space-y-6">
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-500/10 border border-indigo-500/20 text-xs text-indigo-300 font-medium">
              <Activity className="w-3.5 h-3.5" />
              ATLAS · Cloud Consequence Intelligence
            </div>
            <span className="text-[10px] font-mono px-2.5 py-1 rounded-full bg-amber-500/10 border border-amber-500/20 text-amber-300 font-semibold">
              DEMO MODE · OFFLINE SCENARIOS A–E
            </span>
          </div>

          <div className="space-y-3 max-w-3xl">
            <h1 className="text-3xl font-bold text-white leading-tight">
              What happens if a cloud infrastructure change breaks something?
            </h1>
            <p className="text-sm text-gray-300 leading-relaxed">
              In real cloud projects, changing one firewall rule, server, or database can silently knock out other
              services, expose sensitive data, or double your monthly bill. <strong>ATLAS checks all of those
              consequences before anything is deployed.</strong>
            </p>
            <p className="text-xs text-gray-400">
              No AWS account or Terraform CLI installation needed — try our interactive guided demo with built-in cloud scenarios.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <button
              type="button"
              onClick={() => {
                setMode('guided')
                setStep(1)
              }}
              className="btn-primary px-6 py-2.5 text-sm flex items-center gap-2"
              data-testid="btn-start-guided-demo"
            >
              <Sparkles className="w-4 h-4" />
              Start Guided Demo
            </button>
            <button
              type="button"
              onClick={() => navigate('/dashboard')}
              className="btn-secondary px-5 py-2.5 text-sm flex items-center gap-2"
              data-testid="btn-open-workspace"
            >
              <Compass className="w-4 h-4" />
              Open Workspace
            </button>
          </div>
        </div>

        {/* Simple 3-pillar beginner overview */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="atlas-card p-5 space-y-2">
            <Network className="w-5 h-5 text-indigo-400" />
            <h3 className="text-sm font-semibold text-white">1. See What Connects</h3>
            <p className="text-xs text-gray-400 leading-relaxed">
              ATLAS reads your <TermTooltip term="Terraform Plan" /> and draws a map showing which resources depend on each other and the{' '}
              <TermTooltip term="Blast Radius" /> of a change.
            </p>
          </div>
          <div className="atlas-card p-5 space-y-2">
            <ShieldAlert className="w-5 h-5 text-amber-400" />
            <h3 className="text-sm font-semibold text-white">2. Catch Risks & Cost Spikes</h3>
            <p className="text-xs text-gray-400 leading-relaxed">
              Detects <TermTooltip term="SPOF" label="Single Points of Failure" />, public internet exposure, missing encryption, and monthly cost estimates before rollout.
            </p>
          </div>
          <div className="atlas-card p-5 space-y-2">
            <ShieldCheck className="w-5 h-5 text-emerald-400" />
            <h3 className="text-sm font-semibold text-white">3. Prove & Approve Safely</h3>
            <p className="text-xs text-gray-400 leading-relaxed">
              Tests recovery readiness, seals results in a <TermTooltip term="HMAC-SHA256" label="signed Passport" />, and enforces human approval before deployment.
            </p>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-6" data-testid="guided-workflow">
      {/* Header + Progress */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold text-white flex items-center gap-2">
              <Compass className="w-5 h-5 text-indigo-400" />
              ATLAS Guided Beginner Workflow
            </h1>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-500/10 border border-amber-500/20 text-amber-300 font-semibold">
              DEMO MODE
            </span>
          </div>
          <p className="text-xs text-gray-400 mt-0.5">
            Step {step} of {STEPS.length}: {STEPS[step - 1].title}
          </p>
        </div>
        <button
          type="button"
          onClick={() => navigate('/dashboard')}
          className="btn-secondary text-xs"
        >
          Exit to Workspace
        </button>
      </div>

      {/* Stepper Bar (clickable to revisit previous steps) */}
      <div className="grid grid-cols-3 sm:grid-cols-9 gap-1.5">
        {STEPS.map((s) => {
          const isCurrent = s.num === step
          const isUnlocked = s.num <= 2 || Boolean(activeChangeId) || s.num < step
          return (
            <button
              key={s.num}
              type="button"
              disabled={!isUnlocked}
              onClick={() => setStep(s.num)}
              className={cn(
                'p-2 rounded-lg border text-left transition-all text-[11px]',
                isCurrent
                  ? 'bg-indigo-600/20 border-indigo-500 text-white font-semibold'
                  : isUnlocked
                  ? 'bg-gray-900 border-gray-800 text-gray-400 hover:border-gray-700 hover:text-gray-200'
                  : 'bg-gray-950 border-gray-900 text-gray-600 cursor-not-allowed'
              )}
              data-testid={`guided-step-${s.num}`}
            >
              <span className="block text-[9px] font-mono text-indigo-400">STEP {s.num}</span>
              <span className="truncate block">{s.short}</span>
            </button>
          )
        })}
      </div>

      {busyMessage && (
        <div className="p-3.5 rounded-lg bg-indigo-500/10 border border-indigo-500/20 text-xs text-indigo-300 flex items-center gap-2">
          <Loader2 className="w-4 h-4 animate-spin" />
          {busyMessage}
        </div>
      )}

      {actionError && (
        <div className="p-3.5 rounded-lg bg-red-500/10 border border-red-500/20 text-xs text-red-300">
          {actionError}
        </div>
      )}

      {/* Step Content */}
      <div className="atlas-card p-6 space-y-5">
        {step === 1 && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold text-white">Step 1 — Understand ATLAS</h2>
            <p className="text-sm text-gray-300 leading-relaxed">
              When engineers modify cloud servers, networks, or databases with Terraform, they generate a preview file
              called a <TermTooltip term="Terraform Plan" />. Raw Terraform plans can be thousands of lines of JSON and
              don&apos;t tell you: <em>&ldquo;If I delete this database, which API servers break, what is the cost impact, and
              who needs to sign off?&rdquo;</em>
            </p>
            <div className="p-4 rounded-lg bg-gray-950 border border-gray-800 text-xs text-gray-400 space-y-1.5">
              <p className="font-semibold text-gray-200">What you will do in this guided walkthrough:</p>
              <p>• Submit a real sample Terraform plan (zero AWS account required)</p>
              <p>• Inspect its resources, dependency map, risk &amp; security findings, and cost estimate</p>
              <p>• Run a safe counterfactual &amp; chaos simulation</p>
              <p>• Seal the evidence into a verifiable Cloud Consequence Passport and review approval rules</p>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold text-white">Step 2 — Try a Sample Terraform Plan</h2>
            <p className="text-xs text-gray-400">
              Choose one of 5 built-in scenarios (A–E). ATLAS will run its real parser, dependency graph, security rules, and cost estimator.
            </p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {scenarios.map((sc) => (
                <button
                  key={sc.id}
                  type="button"
                  onClick={() => setSelectedScenarioId(sc.id)}
                  className={cn(
                    'p-4 rounded-lg border text-left transition-all',
                    selectedScenarioId === sc.id
                      ? 'bg-indigo-600/15 border-indigo-500'
                      : 'bg-gray-950 border-gray-800 hover:border-gray-700'
                  )}
                  data-testid={`select-${sc.id}`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs font-bold text-white">{sc.title}</span>
                    <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-gray-800 text-indigo-300">
                      {sc.expected_risk}
                    </span>
                  </div>
                  <p className="text-[11px] text-gray-400 leading-relaxed">{sc.summary}</p>
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={runSamplePlan}
              disabled={!chosenScenario || !!busyMessage}
              className="btn-primary text-xs px-5 py-2.5 flex items-center gap-2"
              data-testid="btn-run-sample-scenario"
            >
              <Play className="w-4 h-4" />
              Analyze Selected Scenario &amp; Continue
            </button>
          </div>
        )}

        {step === 3 && !activeChange && (
          <div className="py-8 text-center text-xs text-gray-400 space-y-2">
            <Loader2 className="w-5 h-5 animate-spin text-indigo-400 mx-auto" />
            <p>Loading analyzed infrastructure resources...</p>
          </div>
        )}

        {step === 3 && activeChange && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold text-white">Step 3 — Analyse Infrastructure Resources</h2>
            <p className="text-xs text-gray-400">
              Here is what ATLAS parsed from <strong>{activeChange.title}</strong>:
            </p>
            <div className="grid grid-cols-3 gap-3 text-center">
              <div className="p-3 rounded-lg bg-gray-950 border border-gray-800">
                <div className="text-xl font-bold text-white">{activeChange.parsed_changes?.summary?.total_resources ?? 0}</div>
                <div className="text-[11px] text-gray-500">Total Resources in Plan</div>
              </div>
              <div className="p-3 rounded-lg bg-gray-950 border border-gray-800">
                <div className="text-xl font-bold text-indigo-400">{activeChange.parsed_changes?.summary?.total_changes ?? 0}</div>
                <div className="text-[11px] text-gray-500">Modified Resources</div>
              </div>
              <div className="p-3 rounded-lg bg-gray-950 border border-gray-800">
                <div className="text-xl font-bold text-red-400">{activeChange.parsed_changes?.summary?.destructive_changes ?? 0}</div>
                <div className="text-[11px] text-gray-500">Destructive (Delete / Replace)</div>
              </div>
            </div>
            <div className="max-h-60 overflow-y-auto divide-y divide-gray-800/60 border border-gray-800 rounded-lg">
              {(activeChange.parsed_changes?.resources || [])
                .filter((r) => r.action !== 'no-op')
                .map((r) => (
                  <div key={r.address} className="p-3 flex items-center justify-between text-xs bg-gray-950/60">
                    <div>
                      <span className="font-mono text-gray-200">{r.address}</span>
                      <span className="ml-2 text-[10px] text-gray-500">({r.category})</span>
                    </div>
                    <span className={cn('text-[10px] font-mono px-2 py-0.5 rounded uppercase font-semibold', {
                      'bg-red-500/15 text-red-400': r.action === 'delete' || r.action === 'replace',
                      'bg-emerald-500/15 text-emerald-400': r.action === 'create',
                      'bg-blue-500/15 text-blue-400': r.action === 'update',
                    })}>
                      {r.action}
                    </span>
                  </div>
                ))}
            </div>
          </div>
        )}

        {step === 4 && (!activeChange || !activeChange.assessment?.dependency_graph) && (
          <div className="py-8 text-center text-xs text-gray-400 space-y-2">
            <Network className="w-6 h-6 text-gray-600 mx-auto" />
            <p>{activeChange ? 'No dependency graph nodes found for this plan.' : 'Loading dependency graph...'}</p>
          </div>
        )}

        {step === 4 && activeChange?.assessment?.dependency_graph && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold text-white">Step 4 — Explore Dependency Graph</h2>
            <p className="text-xs text-gray-400">
              Click any resource box below to inspect its upstream dependencies and downstream{' '}
              <TermTooltip term="Blast Radius" />. Solid lines come directly from Terraform references; dashed lines are inferred patterns.
            </p>
            <DependencyGraphView
              topology={activeChange.assessment.dependency_graph}
              highlightedBlastRadius={Object.keys(activeChange.assessment.blast_radius || {})}
            />
          </div>
        )}

        {step === 5 && !activeChange?.assessment && (
          <div className="py-8 text-center text-xs text-gray-400 space-y-2">
            <Loader2 className="w-5 h-5 animate-spin text-indigo-400 mx-auto" />
            <p>Loading risk assessment and cost impact...</p>
          </div>
        )}

        {step === 5 && activeChange?.assessment && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-white">Step 5 — Understand Risk, Security &amp; Cost</h2>
              <span className={severityBadgeClass(activeChange.assessment.risk_level)}>
                RISK SCORE: {Math.round(activeChange.assessment.risk_score)} / 100 ({activeChange.assessment.risk_level.toUpperCase()})
              </span>
            </div>
            <div className="space-y-2.5 max-h-72 overflow-y-auto">
              {activeChange.assessment.risk_findings.map((f) => (
                <div key={f.id} className="p-3.5 rounded-lg bg-gray-950 border border-gray-800 text-xs space-y-1">
                  <div className="flex items-center gap-2">
                    <span className={severityBadgeClass(f.severity)}>{f.severity.toUpperCase()}</span>
                    <span className="font-semibold text-white">{f.title}</span>
                  </div>
                  <p className="text-gray-400">{f.description}</p>
                  <p className="text-indigo-300">How to fix: {f.recommended_action}</p>
                </div>
              ))}
              {secFindings?.map((sf) => (
                <div key={sf.id} className="p-3.5 rounded-lg bg-red-950/20 border border-red-800/40 text-xs space-y-1">
                  <div className="flex items-center gap-2">
                    <span className={severityBadgeClass(sf.severity)}>{sf.check_id} · {sf.severity.toUpperCase()}</span>
                    <span className="font-semibold text-white">{sf.title}</span>
                  </div>
                  <p className="text-gray-400">{sf.description}</p>
                </div>
              ))}
            </div>
            {costReport && (
              <div className="p-3.5 rounded-lg bg-emerald-950/20 border border-emerald-800/40 text-xs flex items-center justify-between">
                <span className="text-gray-300 flex items-center gap-2">
                  <DollarSign className="w-4 h-4 text-emerald-400" />
                  Estimated Monthly Cost Change (Reference Estimate, NOT live billing):
                </span>
                <span className="font-mono font-bold text-white">
                  {costReport.monthly_net_delta >= 0 ? '+' : ''}${costReport.monthly_net_delta.toFixed(2)}/mo
                </span>
              </div>
            )}
          </div>
        )}

        {step === 6 && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold text-white">Step 6 — Compare Counterfactual Scenarios (Simulated)</h2>
            <p className="text-xs text-gray-400">
              What if you enable <TermTooltip term="Multi-AZ" /> redundancy before deploying? Compare cost vs modeled resilience below.
            </p>
            <div className="flex flex-wrap gap-3">
              <button type="button" onClick={runQuickSim} disabled={!!busyMessage} className="btn-primary text-xs flex items-center gap-2" data-testid="btn-guided-sim">
                <Sliders className="w-4 h-4" />
                Compare Single-AZ vs Multi-AZ (db.m5.large)
              </button>
              <button type="button" onClick={() => navigate(`/simulator${activeChangeId ? `?changeId=${activeChangeId}` : ''}`)} className="btn-secondary text-xs">
                Open Full Simulator
              </button>
            </div>
            {simOutput && (
              <div className="p-4 rounded-lg bg-gray-950 border border-indigo-500/30 text-xs space-y-2">
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-300">SIMULATED MODEL ESTIMATE</span>
                <p className="text-white font-medium">{simOutput.recommendation}</p>
                <p className="text-gray-400">
                  Baseline: ${simOutput.baseline.monthly_cost_usd}/mo → Alternative: ${simOutput.alternative.monthly_cost_usd}/mo (+{simOutput.availability_improvement_score}% modeled resilience score)
                </p>
              </div>
            )}
          </div>
        )}

        {step === 7 && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold text-white">Step 7 — Run a Safe Resilience Test</h2>
            <p className="text-xs text-gray-400">
              Run a safe deterministic simulation to evaluate <TermTooltip term="MTTD" />, <TermTooltip term="MTTR" />, and{' '}
              <TermTooltip term="RTO" /> compliance without touching real AWS resources.
            </p>
            <div className="flex flex-wrap gap-3">
              <button type="button" onClick={runQuickChaos} disabled={!!busyMessage} className="btn-primary text-xs flex items-center gap-2" data-testid="btn-guided-chaos">
                <Zap className="w-4 h-4" />
                Run Simulated DB Failover Test
              </button>
              <button type="button" onClick={() => navigate(`/chaos${activeChangeId ? `?changeId=${activeChangeId}` : ''}`)} className="btn-secondary text-xs">
                Open Full Chaos Lab
              </button>
            </div>
            {chaosOutput && (
              <div className="p-4 rounded-lg bg-gray-950 border border-amber-500/30 text-xs space-y-1.5">
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-500/15 text-amber-300">
                  {chaosOutput.execution_mode}
                </span>
                <p className="text-white font-semibold">
                  MTTD: {chaosOutput.mttd_seconds}s · MTTR: {chaosOutput.mttr_seconds}s · Availability: {chaosOutput.availability_percent}%
                </p>
                <p className="text-gray-400">
                  Objective Status: {chaosOutput.objective_met ? 'PASSED (Meets SLO baseline)' : 'BREACHED (Requires redundancy improvement)'}
                </p>
              </div>
            )}
          </div>
        )}

        {step === 8 && activeChange && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold text-white">Step 8 — Generate Cloud Consequence Passport</h2>
            <p className="text-xs text-gray-400">
              Combine your plan summary, risk score, security checks, cost estimate, and recovery tests into a single{' '}
              <TermTooltip term="HMAC-SHA256" /> tamper-evident Passport.
            </p>
            <div className="flex flex-wrap gap-3">
              {isAdmin ? (
                <button type="button" onClick={runQuickPassport} disabled={!!busyMessage} className="btn-primary text-xs flex items-center gap-2" data-testid="btn-guided-passport">
                  <FileText className="w-4 h-4" />
                  {activeChange.passport ? 'Passport Already Issued' : 'Generate Signed Passport'}
                </button>
              ) : (
                <span className="text-xs text-amber-300 bg-amber-500/10 border border-amber-500/20 px-3 py-2 rounded-lg">
                  Admin role required to issue Passports. Proceed to Step 9 to submit this change for review.
                </span>
              )}
              <button type="button" onClick={() => navigate('/passports')} className="btn-secondary text-xs">
                Open Passport Registry (Export PDF / Tamper Demo)
              </button>
            </div>
            {(passportOutput || activeChange.passport) && (
              <div className="p-4 rounded-lg bg-emerald-950/20 border border-emerald-800/40 text-xs space-y-1">
                <p className="text-emerald-300 font-semibold flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4" />
                  Passport Sealed: {(passportOutput || activeChange.passport)?.passport_number}
                </p>
                <p className="font-mono text-[11px] text-gray-400 break-all">
                  SHA-256: {(passportOutput || activeChange.passport)?.content_hash}
                </p>
              </div>
            )}
          </div>
        )}

        {step === 9 && activeChange && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold text-white">Step 9 — Review Governance &amp; Approval Rules</h2>
            <p className="text-xs text-gray-400">
              ATLAS never runs <code className="text-indigo-300">terraform apply</code> automatically. High/Critical changes require a valid Passport, zero unresolved critical security issues, and 2 distinct human reviewers.
            </p>
            {eligibility && (
              <div className="p-4 rounded-lg bg-gray-950 border border-gray-800 text-xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-white">Deployment Eligibility Decision:</span>
                  <span className={cn('px-2.5 py-0.5 rounded font-mono font-bold', eligibility.is_eligible ? 'bg-emerald-500/20 text-emerald-300' : 'bg-red-500/20 text-red-300')}>
                    {eligibility.decision}
                  </span>
                </div>
                <p className="text-gray-400">
                  Approvals: {eligibility.approvals_received} of {eligibility.approvals_required} required
                </p>
                {eligibility.blocking_reasons.length > 0 && (
                  <ul className="list-disc list-inside text-red-300 space-y-1">
                    {eligibility.blocking_reasons.map((b, i) => (
                      <li key={i}>{b}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => navigate(`/governance?changeId=${activeChange.id}`)}
                className="btn-primary text-xs flex items-center gap-2"
              >
                <ShieldCheck className="w-4 h-4" />
                Open Deployment Governance Gate
              </button>
              <button
                type="button"
                onClick={() => navigate(`/changes/${activeChange.id}`)}
                className="btn-secondary text-xs flex items-center gap-2"
              >
                <Layers className="w-4 h-4" />
                View Full Change Report
              </button>
            </div>
          </div>
        )}

        {/* Navigation Footer */}
        <div className="flex items-center justify-between pt-4 border-t border-gray-800">
          <button
            type="button"
            disabled={step <= 1}
            onClick={() => setStep((s) => Math.max(1, s - 1))}
            className="btn-secondary text-xs flex items-center gap-1.5"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Previous Step
          </button>

          <div className="flex items-center gap-3">
            {step === 2 && !activeChangeId && (
              <span className="text-[11px] text-amber-300/90 hidden sm:inline">
                Run a scenario above to unlock Steps 3–9
              </span>
            )}
            {step < STEPS.length ? (
            <button
              type="button"
              disabled={step === 2 && !activeChangeId}
              onClick={() => setStep((s) => Math.min(STEPS.length, s + 1))}
              className="btn-primary text-xs flex items-center gap-1.5"
              data-testid="btn-guided-next"
            >
              Next Step
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          ) : (
            <button
              type="button"
              onClick={() => navigate('/dashboard')}
              className="btn-primary text-xs flex items-center gap-1.5"
            >
              <GitBranch className="w-3.5 h-3.5" />
              Finish Tour &amp; Go to Dashboard
            </button>
          )}
          </div>
        </div>
      </div>
    </div>
  )
}

