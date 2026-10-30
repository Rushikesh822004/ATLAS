import { useQuery } from '@tanstack/react-query'
import { Server, Database, Shield, Network, HardDrive, RefreshCw } from 'lucide-react'
import { infrastructureApi } from '@/services/api'
import { timeAgo } from '@/utils'

export function InfrastructurePage() {
  const { data: snapshots, isLoading, refetch } = useQuery({
    queryKey: ['snapshots'],
    queryFn: infrastructureApi.listSnapshots,
  })

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-bold text-white">Infrastructure Universe</h1>
          <p className="text-sm text-gray-500 mt-0.5">Infrastructure snapshots and resource topology</p>
        </div>
        <button onClick={() => refetch()} className="btn-secondary text-xs">
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {[...Array(3)].map((_, i) => (
            <div key={i} className="atlas-card p-5">
              <div className="skeleton h-4 w-32 mb-3 rounded" />
              <div className="skeleton h-3 w-20 rounded" />
            </div>
          ))}
        </div>
      ) : !snapshots?.length ? (
        <div className="atlas-card p-12 flex flex-col items-center text-center">
          <Server className="w-10 h-10 text-gray-700 mb-4" />
          <h3 className="text-base font-semibold text-gray-300 mb-2">No infrastructure snapshots</h3>
          <p className="text-sm text-gray-500 max-w-sm">
            Import a Terraform plan from the Change Intelligence page to create your first infrastructure snapshot.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {snapshots.map((snapshot) => (
            <div key={snapshot.id} className="atlas-card-hover p-5 cursor-pointer">
              <div className="flex items-start justify-between mb-3">
                <div>
                  <h3 className="text-sm font-semibold text-gray-200">{snapshot.name}</h3>
                  <p className="text-xs text-gray-500 mt-0.5">v{snapshot.version}</p>
                </div>
                <span className="text-xs text-gray-600 font-mono">{snapshot.resource_count} resources</span>
              </div>
              <p className="text-xs text-gray-600">Captured {timeAgo(snapshot.captured_at)}</p>
              <p className="text-[10px] text-gray-700 font-mono mt-1 truncate">SHA: {snapshot.checksum.substring(0, 16)}...</p>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

