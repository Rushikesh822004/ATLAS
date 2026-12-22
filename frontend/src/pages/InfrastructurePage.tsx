import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  Server,
  RefreshCw,
  ArrowLeft,
  Network,
  Shield,
  Database,
  AlertTriangle,
  CheckCircle,
  Clock,
  Layers,
  History,
  GitCompare,
  Search,
  Cloud,
  Activity,
  Trash2,
  Loader2,
  CheckCircle2,
} from 'lucide-react'
import { awsApi, infrastructureApi, memoryApi } from '@/services/api'
import { useAuthStore } from '@/app/store'
import type { CloudWatchMetricsResponse, AWSDiscoveryResult } from '@/types'
import { DependencyGraphView } from '@/components/graph/DependencyGraphView'
import { ModuleGuide } from '@/components/common/ModuleGuide'
import { cn, timeAgo, severityBadgeClass, formatDate, formatLocalDateTime, getApiErrorMessage } from '@/utils'
import type { InfrastructureResource, InfrastructureSnapshot } from '@/types'

function getSnapshotBadge(snap?: InfrastructureSnapshot) {
  if (!snap) {
    return {
      label: 'SNAPSHOT',
      cls: 'bg-gray-800 text-gray-300 border-gray-700',
    }
  }
  const isLive = snap.source_type === 'aws_live_discovery' || snap.version?.startsWith('aws-')
  if (!isLive) {
    return {
      label: 'SEEDED DEMO',
      cls: 'bg-purple-500/15 text-purple-300 border-purple-500/30',
    }
  }
  if (snap.discovery_status === 'partial') {
    return {
      label: 'LIVE AWS · PARTIAL',
      cls: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    }
  }
  if (snap.discovery_status === 'error') {
    return {
      label: 'LIVE AWS · ERROR',
      cls: 'bg-red-500/15 text-red-300 border-red-500/30',
    }
  }
  return {
    label: 'LIVE AWS · COMPLETE',
    cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  }
}

const RESOURCE_ICONS: Record<string, any> = {
  aws_instance: Server,
  aws_rds_instance: Database,
  aws_security_group: Shield,
  aws_subnet: Network,
  aws_vpc: Network,
}

export function InfrastructurePage() {
  const navigate = useNavigate()
  const { user } = useAuthStore()
  const isAdmin = user?.role === 'admin'
  const [activeTab, setActiveTab] = useState<'snapshots' | 'aws' | 'memory' | 'audit'>('snapshots')
  const [selectedSnapshotId, setSelectedSnapshotId] = useState<string | null>(null)
  const [memorySearch, setMemorySearch] = useState('')
  const [baseChangeId, setBaseChangeId] = useState('')
  const [targetChangeId, setTargetChangeId] = useState('')

  // AWS STS Connection & Telemetry state
  const [awsName, setAwsName] = useState('Production AWS Read-Only')
  const [awsRegion, setAwsRegion] = useState('us-east-1')
  const [awsMode, setAwsMode] = useState<'sts_assume_role' | 'ambient_iam'>('sts_assume_role')
  const [awsRoleArn, setAwsRoleArn] = useState('')
  const [awsExternalId, setAwsExternalId] = useState('')
  const [awsBusy, setAwsBusy] = useState<string | null>(null)
  const [awsNotice, setAwsNotice] = useState<string | null>(null)
  const [awsError, setAwsError] = useState<string | null>(null)
  const [discoveryResult, setDiscoveryResult] = useState<AWSDiscoveryResult | null>(null)
  const [cwMetrics, setCwMetrics] = useState<CloudWatchMetricsResponse | null>(null)

  const {
    data: snapshots,
    isLoading: isLoadingSnapshots,
    isError: isErrorSnapshots,
    error: snapshotsError,
    refetch: refetchSnapshots,
  } = useQuery({
    queryKey: ['snapshots'],
    queryFn: infrastructureApi.listSnapshots,
    retry: false,
  })

  const {
    data: resources,
    isLoading: isLoadingResources,
    isError: isErrorResources,
    error: resourcesError,
    refetch: refetchResources,
  } = useQuery({
    queryKey: ['snapshot-resources', selectedSnapshotId],
    queryFn: () => infrastructureApi.getResources(selectedSnapshotId!),
    enabled: !!selectedSnapshotId,
  })

  const {
    data: topology,
    isLoading: isLoadingTopology,
    isError: isErrorTopology,
    error: topologyError,
    refetch: refetchTopology,
  } = useQuery({
    queryKey: ['snapshot-topology', selectedSnapshotId],
    queryFn: () => infrastructureApi.getTopology(selectedSnapshotId!),
    enabled: !!selectedSnapshotId,
  })

  const {
    data: memoryHistory,
    isLoading: isLoadingMemory,
    isError: isErrorMemory,
    error: memoryError,
    refetch: refetchMemory,
  } = useQuery({
    queryKey: ['memory-history', memorySearch],
    queryFn: () => memoryApi.history(memorySearch || undefined),
    enabled: activeTab === 'memory',
    retry: false,
  })

  const {
    data: comparison,
    isLoading: isLoadingComparison,
    isError: isErrorComparison,
    error: comparisonError,
  } = useQuery({
    queryKey: ['memory-compare', baseChangeId, targetChangeId],
    queryFn: () => memoryApi.compare(baseChangeId, targetChangeId),
    enabled: activeTab === 'memory' && !!baseChangeId && !!targetChangeId && baseChangeId !== targetChangeId,
    retry: false,
  })

  const {
    data: auditData,
    isLoading: isLoadingAudit,
    isError: isErrorAudit,
    error: auditError,
    refetch: refetchAudit,
  } = useQuery({
    queryKey: ['memory-audit-events'],
    queryFn: memoryApi.auditEvents,
    enabled: activeTab === 'audit',
    retry: false,
  })

  const {
    data: awsConnData,
    isLoading: isLoadingAws,
    isError: isErrorAws,
    error: awsConnError,
    refetch: refetchAws,
  } = useQuery({
    queryKey: ['aws-connections'],
    queryFn: awsApi.connections,
    enabled: activeTab === 'aws',
    retry: false,
  })

  const handleCreateAwsConn = async (e: React.FormEvent) => {
    e.preventDefault()
    setAwsError(null)
    setAwsNotice(null)
    setAwsBusy('create')
    try {
      await awsApi.createConnection({
        name: awsName.trim(),
        region: awsRegion,
        connection_mode: awsMode,
        role_arn: awsMode === 'sts_assume_role' ? awsRoleArn.trim() : undefined,
        external_id: awsExternalId.trim() || undefined,
      })
      setAwsNotice('AWS STS connection registered. Click "Validate Connection" to verify temporary role assumption.')
      await refetchAws()
    } catch (err: any) {
      setAwsError(err?.response?.data?.detail || err.message || 'Failed to save AWS connection.')
    } finally {
      setAwsBusy(null)
    }
  }

  const handleValidateAws = async (connId: string) => {
    setAwsError(null)
    setAwsNotice(null)
    setDiscoveryResult(null)
    setAwsBusy(`validate-${connId}`)
    try {
      const res = await awsApi.validateConnection(connId)
      if (res.connected) {
        setAwsNotice(`Connected cleanly to AWS Account ${res.connection.account_id} (${res.connection.region}).`)
      } else {
        setAwsError(res.reason || 'AWS connection not verified.')
      }
      await refetchAws()
    } catch (err: any) {
      setAwsError(err?.response?.data?.detail || err.message || 'Validation request failed.')
    } finally {
      setAwsBusy(null)
    }
  }

  const handleDiscoverAws = async (connId: string) => {
    setAwsError(null)
    setAwsNotice(null)
    setAwsBusy(`discover-${connId}`)
    try {
      const res = await awsApi.discover(connId)
      setDiscoveryResult(res)
      setAwsNotice(`Discovered ${res.resources_discovered} live AWS resources into snapshot '${res.snapshot_name}'.`)
      await Promise.all([refetchAws(), refetchSnapshots()])
    } catch (err: any) {
      setAwsError(err?.response?.data?.detail || err.message || 'Discovery failed.')
    } finally {
      setAwsBusy(null)
    }
  }

  const handleMetricsAws = async (connId: string) => {
    setAwsError(null)
    setAwsBusy(`metrics-${connId}`)
    try {
      const res = await awsApi.getMetrics(connId)
      setCwMetrics(res)
    } catch (err: any) {
      setAwsError(err?.response?.data?.detail || err.message || 'Failed to query CloudWatch metrics.')
    } finally {
      setAwsBusy(null)
    }
  }

  const handleDeleteAws = async (connId: string) => {
    setAwsError(null)
    setAwsNotice(null)
    setAwsBusy(`delete-${connId}`)
    try {
      await awsApi.deleteConnection(connId)
      setAwsNotice('AWS connection removed.')
      await refetchAws()
    } catch (err: any) {
      setAwsError(getApiErrorMessage(err, 'Failed to remove AWS connection.'))
    } finally {
      setAwsBusy(null)
    }
  }

  const selectedSnapshot = snapshots?.find((s) => s.id === selectedSnapshotId)
  const spofNames = topology?.single_points_of_failure || []

  // Snapshot Drill-Down View
  if (selectedSnapshotId) {
    const isLoading = isLoadingResources || isLoadingTopology
    const isError = isErrorResources || isErrorTopology
    const errorMessage = (resourcesError as Error)?.message || (topologyError as Error)?.message || 'Failed to load snapshot details'

    return (
      <div className="p-6 max-w-7xl mx-auto space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSelectedSnapshotId(null)}
              className="btn-secondary text-xs flex items-center gap-1.5 py-1.5 px-3"
              id="btn-back-to-snapshots"
            >
              <ArrowLeft className="w-3.5 h-3.5" /> Back to Snapshots
            </button>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl font-bold text-white">
                  {selectedSnapshot?.name || 'Snapshot Details'}
                </h1>
                {selectedSnapshot && (
                  <span
                    className={cn(
                      'text-[10px] font-mono px-2 py-0.5 rounded border font-semibold',
                      getSnapshotBadge(selectedSnapshot).cls
                    )}
                    data-testid="snapshot-detail-source-badge"
                  >
                    {getSnapshotBadge(selectedSnapshot).label}
                  </span>
                )}
                {selectedSnapshot?.version && (
                  <span className="text-xs bg-gray-800 text-gray-300 px-2 py-0.5 rounded font-mono">
                    v{selectedSnapshot.version}
                  </span>
                )}
              </div>
              <p className="text-xs text-gray-400 mt-1 flex flex-wrap items-center gap-2">
                <Clock className="w-3 h-3 text-gray-500" />
                <span>
                  Captured {selectedSnapshot ? `${formatLocalDateTime(selectedSnapshot.captured_at)} (${timeAgo(selectedSnapshot.captured_at)})` : ''}
                </span>
                {selectedSnapshot?.account_id && (
                  <span className="text-gray-300 font-mono">· Account {selectedSnapshot.account_id}</span>
                )}
                {selectedSnapshot?.region && (
                  <span className="text-indigo-300 font-mono">· {selectedSnapshot.region}</span>
                )}
                {selectedSnapshot?.checksum && (
                  <span className="text-gray-500 font-mono">
                    (SHA: {selectedSnapshot.checksum.substring(0, 16)}...)
                  </span>
                )}
              </p>
            </div>
          </div>

          <button
            onClick={() => {
              refetchResources()
              refetchTopology()
            }}
            className="btn-secondary text-xs self-start"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh View
          </button>
        </div>

        {isLoading ? (
          <div className="space-y-4">
            <div className="skeleton h-[450px] w-full rounded-xl" />
            <div className="skeleton h-48 w-full rounded-xl" />
          </div>
        ) : isError ? (
          <div className="atlas-card p-8 text-center text-red-400 space-y-3">
            <AlertTriangle className="w-8 h-8 mx-auto text-red-500" />
            <p className="font-semibold text-sm">Failed to load snapshot resources or topology</p>
            <p className="text-xs text-gray-400">{errorMessage}</p>
            <button
              onClick={() => {
                refetchResources()
                refetchTopology()
              }}
              className="btn-secondary text-xs mt-2"
            >
              Retry
            </button>
          </div>
        ) : !resources || resources.length === 0 ? (
          <div className="atlas-card p-12 text-center text-gray-500">
            <Server className="w-8 h-8 mx-auto mb-2 text-gray-600" />
            <p className="text-sm font-medium text-gray-300">No resources found in this snapshot</p>
            <p className="text-xs text-gray-500 mt-1">This snapshot has no discovered infrastructure records.</p>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {(topology?.inferred_relationships_count ?? 0) > 0 ? (
                <div className="p-3.5 rounded-lg bg-purple-950/20 border border-purple-800/40 text-xs space-y-1">
                  <div className="flex items-center gap-1.5 text-purple-300 font-medium">
                    <Network className="w-3.5 h-3.5 text-purple-400" />
                    <span>Inferred Architectural Relationships</span>
                  </div>
                  <p className="text-gray-400 text-[11px] leading-relaxed">
                    Solid arrows ({topology?.explicit_relationships_count ?? 0}) come from explicit resource references; dashed purple arrows ({topology?.inferred_relationships_count ?? 0}) are inferred from AWS patterns where explicit IDs were absent.
                  </p>
                </div>
              ) : (
                <div className="p-3.5 rounded-lg bg-emerald-950/20 border border-emerald-800/40 text-xs space-y-1" data-testid="explicit-only-banner">
                  <div className="flex items-center gap-1.5 text-emerald-300 font-medium">
                    <Network className="w-3.5 h-3.5 text-emerald-400" />
                    <span>Explicit AWS References Verified (0 Inferred)</span>
                  </div>
                  <p className="text-gray-400 text-[11px] leading-relaxed">
                    All {topology?.explicit_relationships_count ?? topology?.edges.length ?? 0} edge(s) are confirmed explicit AWS references; zero relationships were inferred or fabricated.
                  </p>
                </div>
              )}

              <div className="p-3.5 rounded-lg bg-amber-950/20 border border-amber-800/40 text-xs space-y-1">
                <div className="flex items-center gap-1.5 text-amber-300 font-medium">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
                  <span>Potential Topological Chokepoints ({spofNames.length})</span>
                </div>
                <p className="text-gray-400 text-[11px] leading-relaxed">
                  {spofNames.length > 0 ? (
                    <>
                      <span className="font-mono text-amber-200">{spofNames.join(', ')}</span>{' '}
                      flagged as structural graph articulation point(s) (not a confirmed production SPOF; {topology?.spof_note || 'reflects captured snapshot hierarchy rather than live outage telemetry'}).
                    </>
                  ) : (
                    'No structural graph articulation points detected in this snapshot.'
                  )}
                </p>
              </div>
            </div>

            <div className="atlas-card p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
                    <Layers className="w-4 h-4 text-indigo-400" />
                    Resource Dependency Topology
                  </h2>
                  <p className="text-xs text-gray-500">
                    Interactive dependency graph ({topology?.nodes.length || 0} nodes, {topology?.edges.length || 0} edges · {topology?.connected_components ?? 0} connected component(s) · {topology?.metrics?.is_dag ? 'DAG' : 'Cyclic'})
                  </p>
                </div>
              </div>

              <DependencyGraphView
                topology={topology || null}
                spofBadgeLabel="POTENTIAL CHOKEPOINT"
                spofBadgeTooltip="Potential topological chokepoint based on snapshot structural hierarchy, not a confirmed production SPOF"
              />
            </div>

            <div className="atlas-card p-5 space-y-3">
              <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
                <Server className="w-4 h-4 text-emerald-400" />
                Resource Inventory ({resources.length} resources)
              </h2>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-gray-800 text-gray-400">
                      <th className="py-2.5 px-3 font-medium">Resource Type</th>
                      <th className="py-2.5 px-3 font-medium">Resource Name</th>
                      <th className="py-2.5 px-3 font-medium">Resource ID</th>
                      <th className="py-2.5 px-3 font-medium">Provider &amp; Region</th>
                      <th className="py-2.5 px-3 font-medium">Health Status</th>
                      <th className="py-2.5 px-3 font-medium">Tags</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-800/60 font-mono">
                    {resources.map((res: InfrastructureResource) => {
                      const Icon = RESOURCE_ICONS[res.resource_type] || Server
                      return (
                        <tr key={res.id} className="hover:bg-gray-900/40 transition-colors">
                          <td className="py-3 px-3">
                            <div className="flex items-center gap-2 font-sans font-medium text-gray-200">
                              <Icon className="w-3.5 h-3.5 text-indigo-400" />
                              <span className="font-mono text-xs text-indigo-300">{res.resource_type}</span>
                            </div>
                          </td>
                          <td className="py-3 px-3 text-gray-300 font-sans font-medium">{res.resource_name}</td>
                          <td className="py-3 px-3 text-gray-400 text-[11px]">{res.resource_id}</td>
                          <td className="py-3 px-3 text-gray-400 text-[11px] font-sans">
                            <span className="uppercase text-[10px] px-1 py-0.5 rounded bg-gray-800 text-gray-300 mr-1.5">
                              {res.provider}
                            </span>
                            {res.region || 'global'}
                          </td>
                          <td className="py-3 px-3 font-sans">
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-950/60 border border-emerald-800/40 text-emerald-400">
                              <CheckCircle className="w-2.5 h-2.5" />
                              {res.health_status.toUpperCase()}
                            </span>
                          </td>
                          <td className="py-3 px-3 font-sans">
                            {res.tags && Object.keys(res.tags).length > 0 ? (
                              <div className="flex items-center gap-1 flex-wrap">
                                {Object.entries(res.tags).map(([k, v]) => (
                                  <span key={k} className="px-1.5 py-0.5 rounded bg-gray-900 border border-gray-800 text-[10px] text-gray-400">
                                    {k}: {v}
                                  </span>
                                ))}
                              </div>
                            ) : (
                              <span className="text-gray-600 text-[11px]">—</span>
                            )}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}
      </div>
    )
  }

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white">Infrastructure Universe &amp; Memory</h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Infrastructure snapshots, searchable assessment history, comparison, and audit trail (PostgreSQL / SQLite persistence)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1 bg-gray-900 border border-gray-800 p-1 rounded-lg text-xs max-w-full">
          <button
            type="button"
            onClick={() => setActiveTab('snapshots')}
            className={cn('px-3 py-1.5 rounded-md flex items-center gap-1.5', activeTab === 'snapshots' ? 'bg-indigo-600 text-white' : 'text-gray-400 hover:text-white')}
          >
            <Server className="w-3.5 h-3.5" /> Snapshots
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('aws')}
            className={cn('px-3 py-1.5 rounded-md flex items-center gap-1.5', activeTab === 'aws' ? 'bg-indigo-600 text-white' : 'text-gray-400 hover:text-white')}
            data-testid="tab-aws-integration"
          >
            <Cloud className="w-3.5 h-3.5" /> AWS Connection
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('memory')}
            className={cn('px-3 py-1.5 rounded-md flex items-center gap-1.5', activeTab === 'memory' ? 'bg-indigo-600 text-white' : 'text-gray-400 hover:text-white')}
            data-testid="tab-memory-history"
          >
            <GitCompare className="w-3.5 h-3.5" /> Assessment Memory
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('audit')}
            className={cn('px-3 py-1.5 rounded-md flex items-center gap-1.5', activeTab === 'audit' ? 'bg-indigo-600 text-white' : 'text-gray-400 hover:text-white')}
            data-testid="tab-memory-audit"
          >
            <History className="w-3.5 h-3.5" /> Audit Trail
          </button>
        </div>
      </div>

      <ModuleGuide
        moduleLabel="Modules 02 & 10 · Infrastructure Memory & Topology"
        basis="live_db"
        what="Stores historical infrastructure snapshots, resource dependency maps, assessment comparisons, and audit events."
        why="Tracking topology history and previous risk assessments helps teams understand drift, SPOFs, and who approved what."
        how="Click any Snapshot to inspect resources & topology, switch to 'Assessment Memory' to compare changes, or view 'Audit Trail'."
      />

      {activeTab === 'snapshots' && (
        <>
          <div className="flex justify-end">
            <button onClick={() => refetchSnapshots()} className="btn-secondary text-xs">
              <RefreshCw className="w-3.5 h-3.5" /> Refresh
            </button>
          </div>
          {isLoadingSnapshots ? (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {[...Array(3)].map((_, i) => (
                <div key={i} className="atlas-card p-5">
                  <div className="skeleton h-4 w-32 mb-3 rounded" />
                  <div className="skeleton h-3 w-20 rounded" />
                </div>
              ))}
            </div>
          ) : isErrorSnapshots ? (
            <div className="atlas-card p-8 text-center space-y-2 text-xs">
              <AlertTriangle className="w-7 h-7 text-red-400 mx-auto" />
              <p className="text-red-300 font-medium">Failed to load infrastructure snapshots</p>
              <p className="text-gray-500">{(snapshotsError as Error)?.message || 'Backend API unavailable.'}</p>
              <button type="button" onClick={() => refetchSnapshots()} className="btn-secondary text-xs mx-auto">
                Retry
              </button>
            </div>
          ) : !snapshots?.length ? (
            <div className="atlas-card p-12 flex flex-col items-center text-center">
              <Server className="w-10 h-10 text-gray-700 mb-4" />
              <h3 className="text-base font-semibold text-gray-300 mb-2">No infrastructure snapshots</h3>
              <p className="text-sm text-gray-500 max-w-sm">
                Import a Terraform plan from the Change Intelligence page or seed demo snapshots to begin.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {snapshots.map((snapshot) => {
                const badge = getSnapshotBadge(snapshot)
                return (
                  <div
                    key={snapshot.id}
                    onClick={() => setSelectedSnapshotId(snapshot.id)}
                    className="atlas-card-hover p-5 cursor-pointer transition-all hover:border-indigo-500/50 group flex flex-col justify-between"
                    data-testid={`snapshot-card-${snapshot.id}`}
                    role="button"
                    tabIndex={0}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2 mb-2">
                        <span
                          className={cn('text-[10px] font-mono px-2 py-0.5 rounded border font-semibold', badge.cls)}
                          data-testid={`snapshot-source-badge-${snapshot.id}`}
                        >
                          {badge.label}
                        </span>
                        <span className="text-xs text-gray-300 font-mono bg-gray-900 border border-gray-800 px-2 py-0.5 rounded">
                          {snapshot.resource_count} resources
                        </span>
                      </div>

                      <div className="mb-2">
                        <h3 className="text-sm font-semibold text-gray-200 group-hover:text-indigo-300 transition-colors">
                          {snapshot.name}
                        </h3>
                        <p className="text-[11px] text-gray-500 font-mono mt-0.5">v{snapshot.version}</p>
                      </div>

                      <div className="grid grid-cols-2 gap-1.5 text-[11px] bg-gray-950/70 border border-gray-800/80 rounded p-2 mb-2">
                        <div>
                          <span className="text-gray-500 block text-[10px]">Account</span>
                          <span className="font-mono text-gray-200">{snapshot.account_id || 'Demo Baseline'}</span>
                        </div>
                        <div>
                          <span className="text-gray-500 block text-[10px]">Region</span>
                          <span className="font-mono text-indigo-300">{snapshot.region || 'global'}</span>
                        </div>
                        <div className="col-span-2">
                          <span className="text-gray-500 text-[10px]">Status: </span>
                          <span className="font-mono uppercase text-gray-200 text-[10px]">
                            {snapshot.discovery_status || 'unknown'}
                          </span>
                        </div>
                      </div>

                      <p className="text-[11px] text-gray-400">
                        Captured {formatLocalDateTime(snapshot.captured_at)} ({timeAgo(snapshot.captured_at)})
                      </p>
                      <p className="text-[10px] text-gray-600 font-mono mt-1 truncate">
                        SHA: {snapshot.checksum.substring(0, 16)}...
                      </p>
                    </div>
                    <div className="mt-3 pt-2.5 border-t border-gray-800/80 flex items-center justify-between text-[11px] text-indigo-400">
                      <span>View Resources &amp; Topology →</span>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </>
      )}

      {activeTab === 'aws' && (
        <div className="space-y-5" data-testid="aws-integration-panel">
          <div className="atlas-card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                  <Cloud className="w-4 h-4 text-indigo-400" />
                  Read-Only AWS Account Connection (STS AssumeRole)
                </h2>
                <p className="text-xs text-gray-400 mt-0.5">
                  Uses temporary STS credentials with External ID. Permanent AWS access keys are never entered or stored in ATLAS.
                </p>
              </div>
              <span
                data-testid="aws-overall-status-badge"
                className={cn(
                  'text-[10px] font-mono px-2.5 py-1 rounded border font-semibold',
                  awsConnData?.overall_status === 'CONNECTED'
                    ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20'
                    : 'bg-gray-800 text-gray-400 border-gray-700'
                )}
              >
                {awsConnData?.overall_status || 'NOT CONNECTED'}
              </span>
            </div>

            {awsNotice && (
              <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-300 flex flex-wrap items-center justify-between gap-2">
                <span className="flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 flex-shrink-0" />
                  {awsNotice}
                </span>
                {discoveryResult?.snapshot_id && (
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedSnapshotId(discoveryResult.snapshot_id)
                      setActiveTab('snapshots')
                    }}
                    className="btn-primary text-xs py-1 px-3"
                    data-testid="btn-open-new-snapshot-topology"
                  >
                    Open New Snapshot Topology →
                  </button>
                )}
              </div>
            )}
            {awsError && (
              <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center gap-2" data-testid="aws-error-banner">
                <AlertTriangle className="w-4 h-4 flex-shrink-0" />
                {awsError}
              </div>
            )}

            {isAdmin ? (
              <form onSubmit={handleCreateAwsConn} className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="block text-gray-400 mb-1">Connection Name</label>
                  <input
                    value={awsName}
                    onChange={(e) => setAwsName(e.target.value)}
                    className="input text-xs"
                    required
                    data-testid="input-aws-name"
                  />
                </div>
                <div>
                  <label className="block text-gray-400 mb-1">AWS Region</label>
                  <select value={awsRegion} onChange={(e) => setAwsRegion(e.target.value)} className="input text-xs" data-testid="select-aws-region">
                    <option value="us-east-1">us-east-1 (N. Virginia)</option>
                    <option value="us-west-2">us-west-2 (Oregon)</option>
                    <option value="eu-west-1">eu-west-1 (Ireland)</option>
                    <option value="eu-central-1">eu-central-1 (Frankfurt)</option>
                    <option value="ap-south-1">ap-south-1 (Mumbai)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-gray-400 mb-1">Authentication Mode</label>
                  <select value={awsMode} onChange={(e) => setAwsMode(e.target.value as any)} className="input text-xs">
                    <option value="sts_assume_role">IAM Role Assumption (STS AssumeRole - Recommended)</option>
                    <option value="ambient_iam">Backend Host Ambient IAM Role</option>
                  </select>
                </div>
                {awsMode === 'sts_assume_role' && (
                  <>
                    <div>
                      <label className="block text-gray-400 mb-1">IAM Read-Only Role ARN</label>
                      <input
                        value={awsRoleArn}
                        onChange={(e) => setAwsRoleArn(e.target.value)}
                        placeholder="arn:aws:iam::123456789012:role/ATLASReadOnlyAuditRole"
                        className="input text-xs font-mono"
                        required
                        data-testid="input-aws-role-arn"
                      />
                    </div>
                    <div>
                      <label className="block text-gray-400 mb-1">External ID (Optional)</label>
                      <input
                        value={awsExternalId}
                        onChange={(e) => setAwsExternalId(e.target.value)}
                        placeholder="atlas-external-id-..."
                        className="input text-xs font-mono"
                      />
                    </div>
                  </>
                )}
                <div className="md:col-span-2 flex justify-end">
                  <button type="submit" disabled={awsBusy === 'create'} className="btn-primary text-xs" data-testid="btn-register-aws">
                    {awsBusy === 'create' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : 'Register Read-Only Connection'}
                  </button>
                </div>
              </form>
            ) : (
              <div className="p-3 rounded-lg bg-amber-950/30 border border-amber-800/40 text-xs text-amber-200" data-testid="aws-admin-only-notice">
                Read-Only AWS Status ({(user?.role || 'viewer').toUpperCase()}): Adding, validating, discovering, or deleting AWS STS connections is restricted to <strong>Admin</strong> users.
              </div>
            )}
          </div>

          {/* Registered Connections */}
          <div className="atlas-card p-5 space-y-3">
            <h3 className="text-sm font-semibold text-white">Registered AWS Connections</h3>
            {isLoadingAws ? (
              <div className="skeleton h-20 rounded" />
            ) : isErrorAws ? (
              <div className="p-3 rounded bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center justify-between gap-2" data-testid="aws-connections-error">
                <span>Failed to load AWS connections: {getApiErrorMessage(awsConnError, 'Unavailable')}</span>
                <button type="button" onClick={() => refetchAws()} className="btn-secondary text-[11px] py-1 px-2.5">Retry</button>
              </div>
            ) : !awsConnData?.connections?.length ? (
              <p className="text-xs text-gray-500 py-4 text-center">No AWS connections registered yet. State: NOT CONNECTED.</p>
            ) : (
              <div className="space-y-3">
                {awsConnData.connections.map((c) => (
                  <div key={c.id} className="p-4 rounded-lg bg-gray-950 border border-gray-800 space-y-2.5 text-xs" data-testid={`aws-conn-${c.id}`}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-semibold text-white">{c.name}</span>
                        <span className="ml-2 font-mono text-[11px] text-indigo-300">{c.region}</span>
                        {c.account_id && <span className="ml-2 font-mono text-[11px] text-emerald-400">Account {c.account_id}</span>}
                      </div>
                      <span className={cn(
                        'text-[10px] font-mono px-2 py-0.5 rounded uppercase border',
                        c.status === 'connected' ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20' : 'bg-gray-800 text-gray-400 border-gray-700'
                      )}>
                        {c.status === 'connected' ? 'CONNECTED' : c.status === 'error' ? 'ERROR' : 'NOT CONNECTED'}
                      </span>
                    </div>
                    {c.role_arn && <p className="font-mono text-[11px] text-gray-400 truncate">{c.role_arn}</p>}
                    {c.last_error && <p className="text-[11px] text-red-400">{c.last_error}</p>}
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      {isAdmin && (
                        <>
                          <button
                            type="button"
                            onClick={() => handleValidateAws(c.id)}
                            disabled={awsBusy === `validate-${c.id}`}
                            className="btn-secondary text-xs py-1 px-2.5"
                            data-testid={`btn-validate-aws-${c.id}`}
                          >
                            Validate Connection
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDiscoverAws(c.id)}
                            disabled={awsBusy === `discover-${c.id}`}
                            className="btn-primary text-xs py-1 px-2.5"
                          >
                            Discover Live Resources
                          </button>
                        </>
                      )}
                      <button
                        type="button"
                        onClick={() => handleMetricsAws(c.id)}
                        disabled={awsBusy === `metrics-${c.id}`}
                        className="btn-secondary text-xs py-1 px-2.5 flex items-center gap-1"
                        data-testid={`btn-cw-metrics-${c.id}`}
                      >
                        <Activity className="w-3 h-3 text-emerald-400" />
                        CloudWatch Metrics
                      </button>
                      {isAdmin && (
                        <button
                          type="button"
                          onClick={() => handleDeleteAws(c.id)}
                          className="text-red-400 hover:text-red-300 text-xs py-1 px-2 ml-auto flex items-center gap-1"
                        >
                          <Trash2 className="w-3.5 h-3.5" /> Remove
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {discoveryResult && (
            <div className="atlas-card p-5 space-y-3 text-xs" data-testid="aws-discovery-report">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-white">
                  Discovery Permission Report ({discoveryResult.status.toUpperCase()} · {discoveryResult.resources_discovered} resources)
                </h3>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedSnapshotId(discoveryResult.snapshot_id)
                    setActiveTab('snapshots')
                  }}
                  className="btn-primary text-xs py-1 px-3"
                  data-testid="btn-open-discovered-topology"
                >
                  Open New Snapshot Topology →
                </button>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {Object.entries(discoveryResult.service_permissions).map(([svc, info]) => (
                  <div key={svc} className="p-2.5 rounded bg-gray-950 border border-gray-800">
                    <span className="font-mono text-gray-300 block">{svc}</span>
                    <span className={info.status === 'accessible' ? 'text-emerald-400' : 'text-red-400'}>
                      {info.status} {info.count !== undefined ? `(${info.count})` : ''}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {cwMetrics && (
            <div className="atlas-card p-5 space-y-2 text-xs" data-testid="cloudwatch-metrics-panel">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">CloudWatch Monitoring Telemetry</h3>
                <span className={cn(
                  'text-[10px] font-mono px-2 py-0.5 rounded border',
                  cwMetrics.measurement_type === 'LIVE METRICS'
                    ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20'
                    : 'bg-amber-500/10 text-amber-300 border-amber-500/20'
                )}>
                  {cwMetrics.measurement_type}
                </span>
              </div>
              {cwMetrics.metrics.length === 0 ? (
                <p className="text-gray-400">{cwMetrics.reason || 'No live CloudWatch metrics available.'}</p>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  {cwMetrics.metrics.map((m, i) => (
                    <div key={i} className="p-3 rounded bg-gray-950 border border-gray-800">
                      <span className="text-[10px] font-mono text-indigo-300">{m.namespace} · {m.metric_name}</span>
                      <p className="text-sm font-bold text-white mt-0.5">{m.average} {m.unit}</p>
                      <span className="text-[10px] text-gray-500 font-mono truncate block">{m.resource_id}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {activeTab === 'memory' && (
        <div className="space-y-5">
          {/* Compare Two Assessments */}
          <div className="atlas-card p-5 space-y-4">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <GitCompare className="w-4 h-4 text-indigo-400" />
              Compare Previous Assessments
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <select
                value={baseChangeId}
                onChange={(e) => setBaseChangeId(e.target.value)}
                className="input text-xs"
              >
                <option value="">Select Baseline Change...</option>
                {memoryHistory?.items?.map((it) => (
                  <option key={it.change_id} value={it.change_id}>{it.title} (Rev {it.revision_number})</option>
                ))}
              </select>
              <select
                value={targetChangeId}
                onChange={(e) => setTargetChangeId(e.target.value)}
                className="input text-xs"
              >
                <option value="">Select Comparison Change...</option>
                {memoryHistory?.items?.map((it) => (
                  <option key={it.change_id} value={it.change_id}>{it.title} (Rev {it.revision_number})</option>
                ))}
              </select>
            </div>

            {isLoadingComparison && (
              <div className="skeleton h-16 rounded" />
            )}
            {isErrorComparison && (
              <div className="p-3 rounded bg-red-500/10 border border-red-500/20 text-xs text-red-300" data-testid="memory-compare-error">
                Failed to compare assessments: {getApiErrorMessage(comparisonError, 'Comparison failed.')}
              </div>
            )}
            {comparison && (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 p-4 rounded-lg bg-gray-950 border border-gray-800 text-xs">
                <div>
                  <span className="text-gray-500 block">Risk Score Variance</span>
                  <span className={cn('text-lg font-bold', comparison.deltas.risk_score_delta > 0 ? 'text-red-400' : 'text-emerald-400')}>
                    {comparison.deltas.risk_score_delta > 0 ? '+' : ''}{comparison.deltas.risk_score_delta} pts
                  </span>
                </div>
                <div>
                  <span className="text-gray-500 block">Estimated Monthly Cost Variance</span>
                  <span className="text-lg font-bold text-white">
                    {comparison.deltas.monthly_cost_delta_diff >= 0 ? '+' : ''}${comparison.deltas.monthly_cost_delta_diff.toFixed(2)}/mo
                  </span>
                </div>
                <div>
                  <span className="text-gray-500 block">Resource Changes</span>
                  <span className="text-gray-300">
                    +{comparison.deltas.added_resources.length} added · -{comparison.deltas.removed_resources.length} removed
                  </span>
                </div>
              </div>
            )}
          </div>

          {/* Searchable Change Memory */}
          <div className="atlas-card p-5 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <h2 className="text-sm font-semibold text-white">Searchable Change History</h2>
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-gray-500 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  value={memorySearch}
                  onChange={(e) => setMemorySearch(e.target.value)}
                  placeholder="Search assessments..."
                  className="input pl-8 text-xs py-1.5 w-64"
                />
              </div>
            </div>

            {isLoadingMemory ? (
              <div className="skeleton h-24 rounded" />
            ) : isErrorMemory ? (
              <div className="p-3 rounded bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center justify-between gap-2" data-testid="memory-history-error">
                <span>Failed to load change history: {getApiErrorMessage(memoryError, 'History unavailable.')}</span>
                <button type="button" onClick={() => refetchMemory()} className="btn-secondary text-[11px] py-1 px-2.5">Retry</button>
              </div>
            ) : !memoryHistory?.items?.length ? (
              <p className="text-xs text-gray-500 py-6 text-center">No matching change history records.</p>
            ) : (
              <div className="divide-y divide-gray-800/60 text-xs">
                {memoryHistory.items.map((item) => (
                  <div
                    key={item.change_id}
                    onClick={() => navigate(`/changes/${item.change_id}`)}
                    className="py-3 px-2 flex items-center justify-between gap-4 hover:bg-gray-900/40 cursor-pointer rounded"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-white">{item.title}</span>
                        <span className={severityBadgeClass((item.risk_level || 'info') as any)}>
                          {item.risk_level.toUpperCase()} ({Math.round(item.risk_score || 0)})
                        </span>
                        {item.passport_number && (
                          <span className="font-mono text-[10px] text-indigo-300">{item.passport_number}</span>
                        )}
                      </div>
                      <p className="text-[11px] text-gray-500 mt-0.5">
                        Submitted by {item.created_by} · Rev {item.revision_number} · {formatDate(item.created_at)}
                      </p>
                    </div>
                    <span className="text-indigo-400 text-[11px]">Inspect →</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === 'audit' && (
        <div className="atlas-card p-5 space-y-4">
          <h2 className="text-sm font-semibold text-white">Tenant Audit Event Log</h2>
          {isLoadingAudit ? (
            <div className="skeleton h-24 rounded" />
          ) : isErrorAudit ? (
            <div className="p-3 rounded bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center justify-between gap-2" data-testid="audit-events-error">
              <span>Failed to load audit events: {getApiErrorMessage(auditError, 'Audit trail unavailable.')}</span>
              <button type="button" onClick={() => refetchAudit()} className="btn-secondary text-[11px] py-1 px-2.5">Retry</button>
            </div>
          ) : !auditData?.events?.length ? (
            <p className="text-xs text-gray-500 py-6 text-center">No audit events logged yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-[11px] uppercase text-gray-500 border-b border-gray-800">
                  <tr>
                    <th className="py-2 px-3">Action</th>
                    <th className="py-2 px-3">Resource</th>
                    <th className="py-2 px-3">Actor</th>
                    <th className="py-2 px-3">Details</th>
                    <th className="py-2 px-3">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-800/60">
                  {auditData.events.map((ev) => (
                    <tr key={ev.id}>
                      <td className="py-2.5 px-3 font-mono text-indigo-300">{ev.action}</td>
                      <td className="py-2.5 px-3 text-gray-300">{ev.resource_type}</td>
                      <td className="py-2.5 px-3 text-gray-200">{ev.actor}</td>
                      <td className="py-2.5 px-3 font-mono text-[10px] text-gray-400 truncate max-w-xs">
                        {ev.after_state ? JSON.stringify(ev.after_state) : '—'}
                      </td>
                      <td className="py-2.5 px-3 text-gray-500">{formatDate(ev.occurred_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
