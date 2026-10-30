import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { GitBranch, Plus, Upload, X, Loader2, AlertTriangle } from 'lucide-react'
import { changesApi } from '@/services/api'
import { cn, timeAgo, changeStatusConfig } from '@/utils'

function UploadModal({ onClose }: { onClose: () => void }) {
  const [title, setTitle] = useState('')
  const [planJson, setPlanJson] = useState('')
  const [jsonError, setJsonError] = useState('')
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  const { mutate, isPending, error } = useMutation({
    mutationFn: (data: { title: string; terraform_plan: object }) =>
      changesApi.create(data),
    onSuccess: (change) => {
      queryClient.invalidateQueries({ queryKey: ['changes'] })
      queryClient.invalidateQueries({ queryKey: ['dashboard-stats'] })
      onClose()
      navigate(`/changes/${change.id}`)
    },
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    setJsonError('')
    try {
      const plan = JSON.parse(planJson)
      mutate({ title, terraform_plan: plan })
    } catch {
      setJsonError('Invalid JSON. Please paste a valid Terraform plan.')
    }
  }

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 z-50">
      <div className="atlas-card w-full max-w-2xl">
        <div className="flex items-center justify-between p-5 border-b border-gray-800">
          <h2 className="text-base font-semibold text-white">Submit Terraform Plan</h2>
          <button onClick={onClose} className="p-1 rounded hover:bg-gray-800 text-gray-500">
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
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

          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5">
              Terraform Plan JSON
              <span className="ml-2 text-gray-600 font-normal">
                (from: <code className="font-mono text-indigo-400">terraform show -json tfplan</code>)
              </span>
            </label>
            <textarea
              value={planJson}
              onChange={(e) => setPlanJson(e.target.value)}
              className="input font-mono text-xs h-48 resize-none"
              placeholder='{"format_version": "1.0", "terraform_version": "1.6.0", "resource_changes": [...]}'
              required
            />
            {jsonError && <p className="text-xs text-red-400 mt-1">{jsonError}</p>}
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
  const { data: changes, isLoading } = useQuery({
    queryKey: ['changes'],
    queryFn: changesApi.list,
  })

  return (
    <div className="p-6 max-w-7xl mx-auto">
      {showModal && <UploadModal onClose={() => setShowModal(false)} />}

      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-bold text-white">Change Intelligence</h1>
          <p className="text-sm text-gray-500 mt-0.5">Terraform plan analysis and consequence assessment</p>
        </div>
        <button onClick={() => setShowModal(true)} className="btn-primary">
          <Plus className="w-4 h-4" /> New Analysis
        </button>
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
      ) : !changes?.length ? (
        <div className="atlas-card p-12 flex flex-col items-center text-center">
          <GitBranch className="w-10 h-10 text-gray-700 mb-4" />
          <h3 className="text-base font-semibold text-gray-300 mb-2">No change requests yet</h3>
          <p className="text-sm text-gray-500 mb-4 max-w-sm">
            Submit a Terraform plan to get a complete consequence analysis, dependency graph, and risk assessment.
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
                  <p className="text-sm font-medium text-gray-200">{change.title}</p>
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

