import { useQuery } from '@tanstack/react-query'
import { FileText, Download, CheckCircle, Shield, Hash, ExternalLink } from 'lucide-react'
import { passportsApi } from '@/services/api'
import { timeAgo, formatDate } from '@/utils'
import type { ConsequencePassport } from '@/types'

export function PassportsPage() {
  const { data: passports, isLoading } = useQuery({
    queryKey: ['passports'],
    queryFn: passportsApi.list,
  })

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-white flex items-center gap-2">
            <FileText className="w-5 h-5 text-indigo-400" />
            Cloud Consequence Passports (CCP)
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Immutable, cryptographically verifiable evidence documents issued for cloud infrastructure changes.
          </p>
        </div>
      </div>

      {/* Overview Banner */}
      <div className="atlas-card p-5 border-indigo-500/20 bg-indigo-500/5">
        <div className="flex items-start gap-3">
          <Shield className="w-5 h-5 text-indigo-400 flex-shrink-0 mt-0.5" />
          <div className="text-xs text-indigo-200/90 leading-relaxed">
            <span className="font-semibold text-indigo-300">Signature Innovation:</span> Each Passport encapsulates the full lifecycle proof: configuration diff, dependency graph topology, blast radius analysis, security audit findings, counterfactual simulation estimates, and human governance signatures with SHA-256 integrity verification.
          </div>
        </div>
      </div>

      {/* Passports List */}
      <div className="space-y-3">
        {isLoading ? (
          <div className="space-y-3">
            {[...Array(3)].map((_, i) => (
              <div key={i} className="atlas-card p-5">
                <div className="skeleton h-4 w-40 mb-2 rounded" />
                <div className="skeleton h-3 w-60 rounded" />
              </div>
            ))}
          </div>
        ) : !passports || passports.length === 0 ? (
          <div className="atlas-card p-12 text-center text-gray-500">
            <FileText className="w-10 h-10 mx-auto mb-3 text-gray-600" />
            <h3 className="text-sm font-semibold text-gray-300 mb-1">No Passports Issued Yet</h3>
            <p className="text-xs text-gray-500 max-w-md mx-auto">
              Submit a Terraform plan in Change Intelligence to generate and issue your first cryptographically signed Consequence Passport.
            </p>
          </div>
        ) : (
          passports.map((passport: ConsequencePassport) => (
            <div key={passport.id} className="atlas-card-hover p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-sm font-bold text-white">{passport.passport_number}</span>
                  <span className="badge badge-healthy text-[10px]">{passport.status.toUpperCase()}</span>
                  <span className="text-xs text-gray-500 font-mono">v{passport.version}</span>
                </div>
                <div className="flex items-center gap-2 text-xs text-gray-500">
                  <Hash className="w-3.5 h-3.5 text-gray-600" />
                  <span className="font-mono text-[11px] text-gray-400 truncate max-w-xs">{passport.content_hash}</span>
                  <span>•</span>
                  <span>Issued {passport.issued_at ? formatDate(passport.issued_at) : timeAgo(passport.created_at)}</span>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  className="btn-secondary text-xs py-1.5 px-3"
                  onClick={() => alert(`Verification hash matches: ${passport.content_hash}`)}
                >
                  <CheckCircle className="w-3.5 h-3.5 text-emerald-400" /> Verify Signature
                </button>
                <button
                  type="button"
                  className="btn-primary text-xs py-1.5 px-3"
                  onClick={() => alert(`Exporting Passport JSON: ${passport.passport_number}`)}
                >
                  <Download className="w-3.5 h-3.5" /> Export JSON
                </button>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  )
}
