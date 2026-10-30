import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, CheckSquare, Clock, ShieldCheck, RefreshCw } from 'lucide-react'
import client from '@/services/api'
import { severityBadgeClass, timeAgo } from '@/utils'

export function ResiliencePage() {
  const { data: debtItems, isLoading, refetch } = useQuery({
    queryKey: ['resilience-debt'],
    queryFn: async () => {
      const res = await client.get('/resilience/debt')
      return res.data
    },
  })

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-white flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-amber-400" />
            Resilience Debt Ledger
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Catalog of unaddressed reliability risks, missing health checks, SPOFs, and untested recovery procedures.
          </p>
        </div>
        <button onClick={() => refetch()} className="btn-secondary text-xs py-1.5 px-3">
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {/* Debt Ledger Items */}
      <div className="atlas-card p-5">
        <h2 className="text-sm font-semibold text-gray-200 mb-4">Recorded Resilience Debt Items</h2>

        {isLoading ? (
          <div className="space-y-3">
            {[...Array(3)].map((_, i) => (
              <div key={i} className="skeleton h-12 w-full rounded" />
            ))}
          </div>
        ) : !debtItems || debtItems.length === 0 ? (
          <div className="text-center py-8 text-gray-500 text-xs">
            <ShieldCheck className="w-8 h-8 mx-auto mb-2 text-emerald-500" />
            <p className="text-gray-300 font-medium">No Resilience Debt Logged</p>
            <p className="text-gray-500 mt-0.5">All monitored resources meet redundancy and backup requirements.</p>
          </div>
        ) : (
          <div className="divide-y divide-gray-800">
            {debtItems.map((item: any) => (
              <div key={item.id} className="py-3.5 flex items-center justify-between text-xs">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className={severityBadgeClass(item.severity)}>{item.severity.toUpperCase()}</span>
                    <span className="font-medium text-gray-200 text-sm">{item.title}</span>
                  </div>
                  <div className="flex items-center gap-2 text-gray-500 text-[11px]">
                    <Clock className="w-3 h-3 text-gray-600" />
                    <span>Logged {timeAgo(item.created_at)}</span>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <span className="badge badge-medium text-[11px]">{item.status.toUpperCase()}</span>
                  <button
                    type="button"
                    className="btn-secondary text-xs py-1 px-2.5"
                    onClick={() => alert(`Marking item ${item.id} as remediated`)}
                  >
                    <CheckSquare className="w-3 h-3" /> Remediate
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
