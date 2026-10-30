import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Zap, Play, AlertOctagon, CheckCircle2, XCircle, Clock, ShieldAlert } from 'lucide-react'
import { chaosApi } from '@/services/api'
import { cn, timeAgo, experimentStatusConfig } from '@/utils'
import type { ChaosExperiment } from '@/types'

const EXPERIMENT_TEMPLATES = [
  {
    type: 'container_termination',
    name: 'Container Termination',
    description: 'Simulates random pod/container kill to verify replica recovery and load balancer failover.',
    risk: 'Medium',
    defaultDuration: '60s',
  },
  {
    type: 'cpu_stress',
    name: 'CPU Exhaustion Stress',
    description: 'Generates synthetic CPU pressure to trigger autoscaling policies and monitor latency degradation.',
    risk: 'Low',
    defaultDuration: '120s',
  },
  {
    type: 'memory_pressure',
    name: 'Memory Leak / Pressure',
    description: 'Allocates memory progressively to test OOM-killer behavior and restart thresholds.',
    risk: 'Medium',
    defaultDuration: '90s',
  },
  {
    type: 'network_latency',
    name: 'Network Latency Injection',
    description: 'Injects 200ms round-trip latency to downstream services to evaluate circuit breakers and timeouts.',
    risk: 'High',
    defaultDuration: '180s',
  },
  {
    type: 'database_disconnection',
    name: 'Database Disconnection',
    description: 'Drops database connection pools temporarily to verify connection retry backoffs and read-only mode fallback.',
    risk: 'High',
    defaultDuration: '45s',
  },
]

export function ChaosPage() {
  const [selectedTemplate, setSelectedTemplate] = useState<string | null>(null)

  const { data: experiments, isLoading, refetch } = useQuery({
    queryKey: ['chaos-experiments'],
    queryFn: chaosApi.experiments,
  })

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-white flex items-center gap-2">
            <Zap className="w-5 h-5 text-amber-400" />
            Chaos Engineering Laboratory
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Controlled resilience experimentation in isolated environments. Safety guardrails enforced.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="badge badge-critical flex items-center gap-1">
            <ShieldAlert className="w-3.5 h-3.5" /> Emergency Stop Armed
          </span>
        </div>
      </div>

      {/* Safety Notice */}
      <div className="atlas-card p-4 border-amber-500/20 bg-amber-500/5 flex items-start gap-3">
        <AlertOctagon className="w-5 h-5 text-amber-400 flex-shrink-0 mt-0.5" />
        <div className="text-xs text-amber-200/90 leading-relaxed">
          <span className="font-semibold text-amber-300">Isolated Execution Guardrail:</span> All experiments are restricted to isolated local containers or pre-authorized staging environments. Injection into production infrastructure without explicit dual-operator authorization is blocked by system governance policies.
        </div>
      </div>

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
                  <span className={cn(
                    'badge text-[10px]',
                    tmpl.risk === 'High' ? 'badge-high' : tmpl.risk === 'Medium' ? 'badge-medium' : 'badge-low'
                  )}>
                    {tmpl.risk} Risk
                  </span>
                </div>
                <p className="text-xs text-gray-400 leading-relaxed mb-4">{tmpl.description}</p>
              </div>
              <div className="flex items-center justify-between pt-3 border-t border-gray-800 text-xs">
                <span className="text-gray-500 font-mono">Default: {tmpl.defaultDuration}</span>
                <button
                  type="button"
                  className="btn-secondary py-1 px-2.5 text-xs text-indigo-300 hover:text-white"
                  onClick={(e) => {
                    e.stopPropagation()
                    alert(`Starting experiment simulation: ${tmpl.name}`)
                  }}
                >
                  <Play className="w-3 h-3 text-indigo-400" /> Run in Lab
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Experiment Run History */}
      <div className="atlas-card p-5">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-semibold text-gray-200">Experiment Execution History</h2>
          <button onClick={() => refetch()} className="btn-secondary text-xs py-1">Refresh</button>
        </div>

        {isLoading ? (
          <div className="space-y-2">
            {[...Array(3)].map((_, i) => (
              <div key={i} className="skeleton h-10 w-full rounded" />
            ))}
          </div>
        ) : !experiments || experiments.length === 0 ? (
          <div className="text-center py-8 text-gray-500 text-xs">
            No experiments recorded yet. Select an experiment above to run a resilience validation.
          </div>
        ) : (
          <div className="divide-y divide-gray-800">
            {experiments.map((exp: ChaosExperiment) => {
              const statusCfg = experimentStatusConfig(exp.status)
              return (
                <div key={exp.id} className="py-3 flex items-center justify-between text-xs">
                  <div className="flex items-center gap-3">
                    {exp.result === 'passed' ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-400 flex-shrink-0" />
                    ) : exp.result === 'failed' ? (
                      <XCircle className="w-4 h-4 text-red-400 flex-shrink-0" />
                    ) : (
                      <Clock className="w-4 h-4 text-amber-400 flex-shrink-0" />
                    )}
                    <div>
                      <p className="font-medium text-gray-200">{exp.name}</p>
                      <p className="text-gray-500 text-[11px] font-mono">{exp.type}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-4">
                    <span className={cn('font-medium', statusCfg.color)}>{statusCfg.label}</span>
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
