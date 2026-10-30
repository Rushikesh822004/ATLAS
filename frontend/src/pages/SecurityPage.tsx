import { useQuery } from '@tanstack/react-query'
import { ShieldCheck, ShieldAlert, AlertTriangle, CheckCircle, RefreshCw } from 'lucide-react'
import { securityApi } from '@/services/api'
import { severityBadgeClass, timeAgo } from '@/utils'

export function SecurityPage() {
  const { data: findings, isLoading, refetch } = useQuery({
    queryKey: ['security-findings'],
    queryFn: securityApi.findings,
  })

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-white flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-indigo-400" />
            Security Intelligence
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Static analysis, least-privilege checks, and posture inspection across proposed changes.
          </p>
        </div>
        <button onClick={() => refetch()} className="btn-secondary text-xs py-1.5 px-3">
          <RefreshCw className="w-3.5 h-3.5" /> Refresh Findings
        </button>
      </div>

      {/* Security Policies Overview */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="atlas-card p-4">
          <p className="text-xs text-gray-500">Public Ingress Checks</p>
          <p className="text-xl font-bold text-white mt-1">SEC-001</p>
          <p className="text-[11px] text-gray-400 mt-1">Flags 0.0.0.0/0 and ::/0 rules in Security Groups</p>
        </div>
        <div className="atlas-card p-4">
          <p className="text-xs text-gray-500">IAM Least Privilege</p>
          <p className="text-xl font-bold text-white mt-1">SEC-002</p>
          <p className="text-[11px] text-gray-400 mt-1">Detects wildcard statements and excessive permissions</p>
        </div>
        <div className="atlas-card p-4">
          <p className="text-xs text-gray-500">Data Encryption At Rest</p>
          <p className="text-xl font-bold text-white mt-1">SEC-003</p>
          <p className="text-[11px] text-gray-400 mt-1">Enforces SSE/KMS encryption for S3, EBS, and RDS</p>
        </div>
      </div>

      {/* Active Findings */}
      <div className="atlas-card p-5">
        <h2 className="text-sm font-semibold text-gray-200 mb-4">Active Security Findings</h2>

        {isLoading ? (
          <div className="space-y-3">
            {[...Array(3)].map((_, i) => (
              <div key={i} className="skeleton h-14 w-full rounded" />
            ))}
          </div>
        ) : !findings || findings.length === 0 ? (
          <div className="text-center py-8 text-gray-500 text-xs">
            <CheckCircle className="w-8 h-8 mx-auto mb-2 text-emerald-500" />
            <p className="text-gray-300 font-medium">No Open Security Vulnerabilities</p>
            <p className="text-gray-500 mt-0.5">All analyzed infrastructure configurations adhere to base security policies.</p>
          </div>
        ) : (
          <div className="space-y-3">
            {findings.map((f: any) => (
              <div key={f.id} className="p-4 rounded-lg bg-gray-950 border border-gray-800 space-y-2">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className={severityBadgeClass(f.severity)}>{f.severity.toUpperCase()}</span>
                    <span className="font-mono text-xs text-indigo-400">{f.check_id}</span>
                    <span className="text-sm font-medium text-gray-200">{f.title}</span>
                  </div>
                  <span className="text-xs text-gray-500">{timeAgo(f.found_at)}</span>
                </div>
                <div className="text-xs text-gray-400 leading-relaxed pl-2 border-l-2 border-indigo-500/30">
                  <span className="font-semibold text-gray-300">Remediation: </span>
                  {f.remediation}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
