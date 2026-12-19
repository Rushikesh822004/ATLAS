import { useState, useRef } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { GitBranch, Plus, Upload, X, Loader2, AlertTriangle, FileCode } from 'lucide-react'
import { changesApi } from '@/services/api'
import { TermTooltip } from '@/components/common/TermTooltip'
import { ModuleGuide } from '@/components/common/ModuleGuide'
import { cn, timeAgo, changeStatusConfig } from '@/utils'

const SAMPLE_PLAN = {
  format_version: "1.0",
  terraform_version: "1.6.0",
  resource_changes: [
    {
      address: "aws_rds_instance.primary_db",
      type: "aws_rds_instance",
      name: "primary_db",
      action_reason: "replace_because_cannot_update",
      change: {
        actions: ["delete", "create"],
        before: { identifier: "prod-customer-db", instance_class: "db.m5.large" },
        after: { identifier: "prod-customer-db-v2", instance_class: "db.r5.large" },
        replace_paths: [["instance_class"]]
      }
    },
    {
      address: "aws_security_group.frontend_sg",
      type: "aws_security_group",
      name: "frontend_sg",
      change: {
        actions: ["update"],
        before: { ingress: [{ cidr_blocks: ["10.0.0.0/16"], from_port: 443, to_port: 443, protocol: "tcp" }] },
        after: { ingress: [{ cidr_blocks: ["0.0.0.0/0"], from_port: 443, to_port: 443, protocol: "tcp" }] }
      }
    },
    {
      address: "aws_instance.api_gateway_node",
      type: "aws_instance",
      name: "api_gateway_node",
      change: {
        actions: ["create"],
        after: { instance_type: "c6i.xlarge", ami: "ami-0123456789abcdef0" }
      }
    }
  ]
}

function UploadModal({ onClose }: { onClose: () => void }) {
  const [title, setTitle] = useState('Production Resilience Evaluation')
  const [planJson, setPlanJson] = useState('')
  const [jsonError, setJsonError] = useState('')
  const [isDragging, setIsDragging] = useState(false)
  const [forceReanalysis, setForceReanalysis] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  const { data: scenariosData } = useQuery({
    queryKey: ['demo-scenarios'],
    queryFn: changesApi.scenarios,
  })

  const { mutate, isPending, error } = useMutation({
    mutationFn: (data: { title: string; terraform_plan: object; force_reanalysis?: boolean }) =>
      changesApi.create(data),
    onSuccess: (change) => {
      queryClient.invalidateQueries({ queryKey: ['changes'] })
      queryClient.invalidateQueries({ queryKey: ['dashboard-stats'] })
      onClose()
      navigate(`/changes/${change.id}`)
    },
  })

  const handleFileDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(false)
    const file = e.dataTransfer.files?.[0]
    if (file) readFile(file)
  }

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) readFile(file)
  }

  const readFile = (file: File) => {
    const reader = new FileReader()
    reader.onload = (event) => {
      const content = event.target?.result as string
      setPlanJson(content)
      setJsonError('')
      if (!title || title === 'Production Resilience Evaluation') {
        setTitle(file.name.replace(/\.[^/.]+$/, ''))
      }
    }
    reader.readAsText(file)
  }

  const handleLoadSample = () => {
    setTitle('Q4 Production Database & Gateway Migration')
    setPlanJson(JSON.stringify(SAMPLE_PLAN, null, 2))
    setJsonError('')
  }

  const handleSelectScenario = (scenarioId: string) => {
    const sc = scenariosData?.scenarios?.find((s) => s.id === scenarioId)
    if (!sc) return
    setTitle(sc.title)
    setPlanJson(JSON.stringify(sc.terraform_plan, null, 2))
    setJsonError('')
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    setJsonError('')
    try {
      const plan = JSON.parse(planJson)
      mutate({ title, terraform_plan: plan, force_reanalysis: forceReanalysis })
    } catch {
      setJsonError('Invalid JSON format. Export your plan with `terraform show -json tfplan`, or pick a built-in scenario above.')
    }
  }

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 z-50">
      <div className="atlas-card w-full max-w-2xl max-h-[90vh] flex flex-col">
        <div className="flex items-center justify-between p-5 border-b border-gray-800">
          <div className="flex items-center gap-2">
            <Upload className="w-4 h-4 text-indigo-400" />
            <h2 className="text-base font-semibold text-white">Submit Terraform Plan</h2>
          </div>
          <button onClick={onClose} className="p-1 rounded hover:bg-gray-800 text-gray-500">
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4 overflow-y-auto">
          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5">Change Title</label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="input"
              placeholder="e.g. Add RDS read replica for reporting"
              required
              minLength={3}
            />
          </div>

          {/* Built-in Demo Scenarios Selector */}
          {scenariosData?.scenarios && scenariosData.scenarios.length > 0 && (
            <div className="p-3 rounded-lg bg-indigo-500/5 border border-indigo-500/20 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-indigo-300">Load Self-Contained Test Scenario (A–E)</span>
                <span className="text-[10px] text-gray-500">No AWS account needed</span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {scenariosData.scenarios.map((sc) => (
                  <button
                    key={sc.id}
                    type="button"
                    onClick={() => handleSelectScenario(sc.id)}
                    className="text-[11px] px-2.5 py-1 rounded bg-gray-900 hover:bg-indigo-600/20 border border-gray-800 hover:border-indigo-500/40 text-gray-300 transition-colors"
                  >
                    {sc.code}: {sc.category}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* File Dropzone */}
          <div
            onDragOver={(e) => { e.preventDefault(); setIsDragging(true) }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleFileDrop}
            onClick={() => fileInputRef.current?.click()}
            className={cn(
              'border-2 border-dashed rounded-lg p-4 text-center cursor-pointer transition-colors',
              isDragging ? 'border-indigo-500 bg-indigo-500/10' : 'border-gray-800 hover:border-gray-700 bg-gray-950'
            )}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".json"
              className="hidden"
              onChange={handleFileSelect}
            />
            <FileCode className="w-7 h-7 mx-auto text-gray-500 mb-1.5" />
            <p className="text-xs font-medium text-gray-300">
              Drag and drop your <code className="text-indigo-400">tfplan.json</code> here, or <span className="text-indigo-400 underline">browse</span>
            </p>
            <p className="text-[10px] text-gray-500 mt-1">Accepts JSON generated by `terraform show -json tfplan` (read-only analysis, never runs apply)</p>
          </div>

          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label className="text-xs font-medium text-gray-400">
                Terraform Plan JSON
              </label>
              <button
                type="button"
                onClick={handleLoadSample}
                className="text-[11px] text-indigo-400 hover:text-indigo-300 font-medium"
              >
                + Load Quick Sample Plan
              </button>
            </div>
            <textarea
              value={planJson}
              onChange={(e) => setPlanJson(e.target.value)}
              className="input font-mono text-xs h-36 resize-none"
              placeholder='{"format_version": "1.0", "terraform_version": "1.6.0", "resource_changes": [...]}'
              required
            />
            {jsonError && <p className="text-xs text-red-400 mt-1">{jsonError}</p>}
          </div>

          <div className="flex items-center gap-2 pt-1">
            <input
              id="force-reanalysis"
              type="checkbox"
              checked={forceReanalysis}
              onChange={(e) => setForceReanalysis(e.target.checked)}
              className="rounded border-gray-800 bg-gray-900 text-indigo-600 focus:ring-0"
            />
            <label htmlFor="force-reanalysis" className="text-xs text-gray-300">
              Force re-analysis (create new revision even if identical plan HMAC exists)
            </label>
          </div>

          {error && (
            <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-red-400 text-xs flex items-center gap-2">
              <AlertTriangle className="w-3.5 h-3.5 flex-shrink-0" />
              {(error as { response?: { data?: { detail?: string } } })?.response?.data?.detail || 'Submission failed.'}
            </div>
          )}

          <div className="flex gap-3 pt-2">
            <button type="submit" className="btn-primary" disabled={isPending}>
              {isPending ? <><Loader2 className="w-4 h-4 animate-spin" /> Analyzing...</> : <><Upload className="w-4 h-4" /> Submit for Analysis</>}
            </button>
            <button type="button" onClick={onClose} className="btn-secondary">Cancel</button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function ChangesPage() {
  const [showModal, setShowModal] = useState(false)
  const navigate = useNavigate()
  const { data: changes, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['changes'],
    queryFn: changesApi.list,
    retry: false,
  })

  return (
    <div className="p-6 max-w-7xl mx-auto">
      {showModal && <UploadModal onClose={() => setShowModal(false)} />}

      <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
        <div>
          <h1 className="text-xl font-bold text-white">Change Intelligence</h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Upload a <TermTooltip term="Terraform Plan" /> or run built-in scenarios A–E
          </p>
        </div>
        <button onClick={() => setShowModal(true)} className="btn-primary">
          <Plus className="w-4 h-4" /> New Analysis
        </button>
      </div>

      <div className="mb-6">
        <ModuleGuide
          moduleLabel="Modules 01 & 03 · Discovery & Consequence Analysis"
          basis="rule_based"
          what="Parses Terraform Plan JSON changes, masks sensitive variables, builds a dependency graph, and scores operational risk."
          why="Spotting destructive replacements, security exposures, or high blast radius before merging prevents production outages."
          how="Click 'New Analysis' to load built-in Scenarios A–E or upload `terraform show -json`, then inspect the full report."
        />
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {[...Array(3)].map((_, i) => (
            <div key={i} className="atlas-card p-4">
              <div className="skeleton h-4 w-48 mb-2 rounded" />
              <div className="skeleton h-3 w-32 rounded" />
            </div>
          ))}
        </div>
      ) : isError ? (
        <div className="atlas-card p-8 text-center space-y-2 text-xs" data-testid="changes-error-state">
          <AlertTriangle className="w-7 h-7 text-red-400 mx-auto" />
          <p className="text-red-300 font-medium">Failed to load Terraform change assessments</p>
          <p className="text-gray-500">{(error as Error)?.message || 'Backend API request failed.'}</p>
          <button type="button" onClick={() => refetch()} className="btn-secondary text-xs mx-auto">
            Retry
          </button>
        </div>
      ) : !changes?.length ? (
        <div className="atlas-card p-12 flex flex-col items-center text-center">
          <GitBranch className="w-10 h-10 text-gray-700 mb-4" />
          <h3 className="text-base font-semibold text-gray-300 mb-2">No change requests yet</h3>
          <p className="text-sm text-gray-500 mb-4 max-w-sm">
            Submit a Terraform plan or load a sample scenario to view dependency topology, blast radius, cost, and risk findings.
          </p>
          <button onClick={() => setShowModal(true)} className="btn-primary">
            <Plus className="w-4 h-4" /> Submit First Plan
          </button>
        </div>
      ) : (
        <div className="space-y-2">
          {changes.map((change) => {
            const statusCfg = changeStatusConfig(change.status)
            return (
              <div
                key={change.id}
                onClick={() => navigate(`/changes/${change.id}`)}
                className="atlas-card-hover p-4 cursor-pointer flex items-center gap-4"
              >
                <GitBranch className="w-4 h-4 text-gray-600 flex-shrink-0" />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <p className="text-sm font-medium text-gray-200">{change.title}</p>
                    {change.revision_number && change.revision_number > 1 && (
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-gray-800 text-gray-400">
                        Rev {change.revision_number}
                      </span>
                    )}
                  </div>
                  {change.description && (
                    <p className="text-xs text-gray-500 truncate mt-0.5">{change.description}</p>
                  )}
                </div>
                <div className="flex items-center gap-3 flex-shrink-0">
                  <span className={cn('text-xs px-2 py-0.5 rounded-md font-medium', statusCfg.color, statusCfg.bg)}>
                    {statusCfg.label}
                  </span>
                  <span className="text-xs text-gray-600">{timeAgo(change.created_at)}</span>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
