import { useMemo, useState } from 'react'
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  Node,
  Edge,
  MarkerType,
} from 'reactflow'
import 'reactflow/dist/style.css'
import {
  Server,
  Database,
  Shield,
  Network,
  AlertTriangle,
  Search,
  X,
  ArrowUpRight,
  ArrowDownLeft,
  Info,
} from 'lucide-react'
import { cn } from '@/utils'
import type { GraphNode, GraphTopology } from '@/types'

interface DependencyGraphViewProps {
  topology: GraphTopology | null
  highlightedBlastRadius?: string[]
  spofBadgeLabel?: string
  spofBadgeTooltip?: string
  onNodeSelect?: (node: GraphNode | null) => void
}

const CATEGORY_COLORS: Record<string, { border: string; bg: string; icon: any }> = {
  compute: { border: 'border-blue-500', bg: 'bg-blue-950/80', icon: Server },
  database: { border: 'border-purple-500', bg: 'bg-purple-950/80', icon: Database },
  network: { border: 'border-emerald-500', bg: 'bg-emerald-950/80', icon: Network },
  security: { border: 'border-amber-500', bg: 'bg-amber-950/80', icon: Shield },
  load_balancer: { border: 'border-cyan-500', bg: 'bg-cyan-950/80', icon: Network },
  storage: { border: 'border-teal-500', bg: 'bg-teal-950/80', icon: Database },
  other: { border: 'border-gray-600', bg: 'bg-gray-900', icon: Server },
}

export function DependencyGraphView({
  topology,
  highlightedBlastRadius = [],
  spofBadgeLabel,
  spofBadgeTooltip,
  onNodeSelect,
}: DependencyGraphViewProps) {
  const [searchQuery, setSearchQuery] = useState('')
  const [categoryFilter, setCategoryFilter] = useState<string>('all')
  const [showInferred, setShowInferred] = useState(true)
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null)

  const selectedNode = useMemo(
    () => topology?.nodes?.find((n) => n.id === selectedNodeId) || null,
    [topology, selectedNodeId]
  )

  // Connected neighbors of currently selected node
  const selectedHighlightSet = useMemo(() => {
    if (!selectedNodeId || !topology) return new Set<string>()
    const set = new Set<string>([selectedNodeId])
    for (const edge of topology.edges || []) {
      if (edge.source === selectedNodeId) set.add(edge.target)
      if (edge.target === selectedNodeId) set.add(edge.source)
    }
    return set
  }, [selectedNodeId, topology])

  const categories = useMemo(() => {
    const set = new Set<string>()
    for (const n of topology?.nodes || []) {
      if (n.category) set.add(n.category)
    }
    return Array.from(set).sort()
  }, [topology])

  const { nodes, edges } = useMemo(() => {
    if (!topology || !topology.nodes || topology.nodes.length === 0) {
      return { nodes: [], edges: [] }
    }

    const q = searchQuery.trim().toLowerCase()
    const visibleRawNodes = topology.nodes.filter((node) => {
      if (categoryFilter !== 'all' && node.category !== categoryFilter) return false
      if (q && !node.id.toLowerCase().includes(q) && !node.type.toLowerCase().includes(q)) return false
      return true
    })
    const visibleIds = new Set(visibleRawNodes.map((n) => n.id))

    const flowNodes: Node[] = visibleRawNodes.map((node, index) => {
      const isBlastTarget = highlightedBlastRadius.includes(node.id)
      const isSelected = node.id === selectedNodeId
      const isNeighbor = selectedNodeId ? selectedHighlightSet.has(node.id) : true
      const config = CATEGORY_COLORS[node.category] || CATEGORY_COLORS.other
      const Icon = config.icon

      const cols = Math.max(3, Math.ceil(Math.sqrt(visibleRawNodes.length)))
      const row = Math.floor(index / cols)
      const col = index % cols
      const x = col * 270 + 40
      const y = row * 155 + 40

      return {
        id: node.id,
        position: { x, y },
        data: {
          label: (
            <div
              className={cn(
                'px-3 py-2 rounded-lg border text-left transition-all shadow-md min-w-[200px]',
                config.border,
                config.bg,
                isSelected ? 'ring-2 ring-indigo-400 ring-offset-2 ring-offset-gray-950 scale-[1.03]' : '',
                !isSelected && isBlastTarget ? 'ring-2 ring-red-500 ring-offset-1 ring-offset-gray-950' : '',
                node.is_spof ? 'border-dashed border-amber-400' : '',
                selectedNodeId && !isNeighbor ? 'opacity-40' : 'opacity-100'
              )}
            >
              <div className="flex items-center gap-2 mb-1">
                <Icon className="w-3.5 h-3.5 text-gray-300 flex-shrink-0" />
                <span className="text-[11px] font-mono text-gray-200 truncate max-w-[165px]" title={node.id}>
                  {node.id}
                </span>
              </div>
              <div className="flex items-center flex-wrap gap-1 mt-1">
                <span className="text-[9px] uppercase px-1 py-0.5 rounded bg-gray-800 text-gray-400">{node.type}</span>
                {node.action && node.action !== 'no-op' && (
                  <span className={cn('text-[9px] uppercase px-1 py-0.5 rounded font-semibold', {
                    'bg-red-900/60 text-red-300': node.action === 'delete',
                    'bg-orange-900/60 text-orange-300': node.action === 'replace',
                    'bg-emerald-900/60 text-emerald-300': node.action === 'create',
                    'bg-blue-900/60 text-blue-300': node.action === 'update',
                  })}>
                    {node.action}
                  </span>
                )}
                {node.is_spof && (
                  <span
                    className={cn(
                      'text-[9px] px-1.5 py-0.5 rounded font-semibold flex items-center gap-0.5',
                      spofBadgeLabel ? 'bg-amber-900/60 text-amber-300 border border-amber-700/50' : 'bg-red-900/60 text-red-300'
                    )}
                    title={spofBadgeTooltip || node.criticality_reason || 'Single Point of Failure'}
                  >
                    <AlertTriangle className="w-2.5 h-2.5" /> {spofBadgeLabel || 'SPOF'}
                  </span>
                )}
              </div>
            </div>
          ),
        },
      }
    })

    const flowEdges: Edge[] = (topology.edges || [])
      .filter((edge) => {
        if (!visibleIds.has(edge.source) || !visibleIds.has(edge.target)) return false
        if (!showInferred && edge.is_inferred) return false
        return true
      })
      .map((edge) => {
        const isInferred = edge.is_inferred ?? false
        const isHighlighted = selectedNodeId
          ? edge.source === selectedNodeId || edge.target === selectedNodeId
          : false
        const edgeColor = isHighlighted ? '#fbbf24' : isInferred ? '#a855f7' : '#6366f1'
        return {
          id: edge.id,
          source: edge.source,
          target: edge.target,
          animated: !isInferred || isHighlighted,
          label: isInferred ? 'Inferred' : edge.label || 'Depends on',
          labelStyle: { fill: '#d1d5db', fontSize: 9, fontFamily: 'monospace' },
          labelBgStyle: { fill: '#111827', fillOpacity: 0.9, rx: 4, ry: 4 },
          labelBgPadding: [4, 2] as [number, number],
          style: {
            stroke: edgeColor,
            strokeWidth: isHighlighted ? 2.5 : 1.5,
            strokeDasharray: isInferred ? '4 3' : undefined,
            opacity: selectedNodeId && !isHighlighted ? 0.25 : 1,
          },
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: edgeColor,
          },
        }
      })

    return { nodes: flowNodes, edges: flowEdges }
  }, [topology, highlightedBlastRadius, spofBadgeLabel, spofBadgeTooltip, searchQuery, categoryFilter, showInferred, selectedNodeId, selectedHighlightSet])

  if (!topology || !topology.nodes || topology.nodes.length === 0) {
    return (
      <div className="atlas-card p-12 text-center text-gray-500">
        <Network className="w-8 h-8 mx-auto mb-2 text-gray-600" />
        <p className="text-xs">No graph topology data available for this view.</p>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {/* Graph Toolbar: Search, Filter, Toggle Inferred, Legend */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2 flex-wrap">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-gray-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search node..."
              className="bg-gray-900 border border-gray-800 rounded-lg pl-8 pr-3 py-1.5 text-xs text-gray-200 placeholder-gray-600 focus:outline-none focus:border-indigo-500 w-44"
              data-testid="graph-search-input"
            />
          </div>
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="bg-gray-900 border border-gray-800 rounded-lg px-2.5 py-1.5 text-xs text-gray-200 focus:outline-none focus:border-indigo-500"
            data-testid="graph-category-filter"
          >
            <option value="all">All Categories</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <label className="flex items-center gap-1.5 text-[11px] text-gray-400 cursor-pointer px-2 py-1 rounded bg-gray-900 border border-gray-800">
            <input
              type="checkbox"
              checked={showInferred}
              onChange={(e) => setShowInferred(e.target.checked)}
              className="rounded border-gray-700 bg-gray-950 text-purple-500 focus:ring-0"
            />
            <span>Show Inferred Edges</span>
          </label>
        </div>

        <div className="flex items-center gap-3 text-[11px] text-gray-400">
          <span className="flex items-center gap-1">
            <span className="w-3 h-0.5 bg-indigo-500 inline-block" /> Explicit ref
          </span>
          <span className="flex items-center gap-1">
            <span className="w-3 h-0.5 border-t border-dashed border-purple-400 inline-block" /> Inferred
          </span>
          <span className="text-gray-500 font-mono">Click node to inspect</span>
        </div>
      </div>

      {/* Canvas + Optional Side Inspector */}
      <div className={cn('grid gap-3', selectedNode ? 'grid-cols-1 lg:grid-cols-3' : 'grid-cols-1')}>
        <div
          className={cn(
            'h-[440px] bg-gray-950 rounded-xl border border-gray-800 overflow-hidden relative',
            selectedNode ? 'lg:col-span-2' : ''
          )}
        >
          <ReactFlow
            nodes={nodes}
            edges={edges}
            fitView
            onNodeClick={(_, n) => {
              const found = topology.nodes.find((tn) => tn.id === n.id) || null
              setSelectedNodeId(n.id === selectedNodeId ? null : n.id)
              onNodeSelect?.(n.id === selectedNodeId ? null : found)
            }}
            onPaneClick={() => {
              setSelectedNodeId(null)
              onNodeSelect?.(null)
            }}
          >
            <Background color="#1f2937" gap={16} />
            <Controls className="bg-gray-900 border border-gray-800 text-gray-200" />
            <MiniMap
              nodeColor={(n) =>
                n.id === selectedNodeId
                  ? '#fbbf24'
                  : highlightedBlastRadius.includes(n.id)
                  ? '#ef4444'
                  : '#6366f1'
              }
              className="bg-gray-900 border border-gray-800 rounded-lg"
            />
          </ReactFlow>
        </div>

        {/* Selected Node Details Panel */}
        {selectedNode && (
          <div className="atlas-card p-4 space-y-3 h-[440px] overflow-y-auto" data-testid="graph-node-inspector">
            <div className="flex items-start justify-between gap-2 pb-2 border-b border-gray-800">
              <div className="min-w-0">
                <span className="text-[10px] font-mono uppercase text-indigo-400 block">Selected Resource</span>
                <h4 className="text-xs font-mono font-bold text-white break-all">{selectedNode.id}</h4>
              </div>
              <button
                type="button"
                onClick={() => {
                  setSelectedNodeId(null)
                  onNodeSelect?.(null)
                }}
                className="p-1 rounded hover:bg-gray-800 text-gray-500"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="p-2 rounded bg-gray-900/70 border border-gray-800">
                <span className="text-[10px] text-gray-500 block">Type</span>
                <span className="font-mono text-[11px] text-gray-200">{selectedNode.type}</span>
              </div>
              <div className="p-2 rounded bg-gray-900/70 border border-gray-800">
                <span className="text-[10px] text-gray-500 block">Planned Action</span>
                <span className="font-mono text-[11px] uppercase text-white">{selectedNode.action}</span>
              </div>
            </div>

            <div className="p-2.5 rounded bg-indigo-500/5 border border-indigo-500/20 text-xs space-y-1">
              <span className="text-[10px] font-semibold text-indigo-300 flex items-center gap-1">
                <Info className="w-3 h-3" /> Why This Node Matters
              </span>
              <p className="text-[11px] text-gray-300 leading-relaxed">
                {selectedNode.criticality_reason ||
                  (selectedNode.is_spof
                    ? 'Acts as a Single Point of Failure connecting dependent infrastructure.'
                    : selectedNode.is_critical
                    ? 'Core infrastructure resource.'
                    : 'Workload resource in the dependency graph.')}
              </p>
            </div>

            <div>
              <span className="text-[11px] font-semibold text-gray-400 flex items-center gap-1 mb-1">
                <ArrowUpRight className="w-3 h-3 text-indigo-400" />
                Depends On (Upstream: {selectedNode.upstream?.length ?? 0})
              </span>
              {selectedNode.upstream && selectedNode.upstream.length > 0 ? (
                <div className="flex flex-wrap gap-1">
                  {selectedNode.upstream.map((u) => (
                    <button
                      type="button"
                      key={u}
                      onClick={() => setSelectedNodeId(u)}
                      className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-gray-900 border border-gray-800 text-indigo-300 hover:border-indigo-500"
                    >
                      {u}
                    </button>
                  ))}
                </div>
              ) : (
                <p className="text-[11px] text-gray-600">No upstream dependencies</p>
              )}
            </div>

            <div>
              <span className="text-[11px] font-semibold text-gray-400 flex items-center gap-1 mb-1">
                <ArrowDownLeft className="w-3 h-3 text-red-400" />
                Impacted If Changed (Downstream: {selectedNode.downstream?.length ?? 0})
              </span>
              {selectedNode.downstream && selectedNode.downstream.length > 0 ? (
                <div className="flex flex-wrap gap-1">
                  {selectedNode.downstream.map((d) => (
                    <button
                      type="button"
                      key={d}
                      onClick={() => setSelectedNodeId(d)}
                      className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-red-950/30 border border-red-800/40 text-red-300 hover:border-red-500"
                    >
                      {d}
                    </button>
                  ))}
                </div>
              ) : (
                <p className="text-[11px] text-gray-600">No downstream dependents (leaf node)</p>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Edge direction note */}
      <p className="text-[10px] text-gray-500">
        Direction convention: arrows point from dependent resource to the resource it relies on (A → B means A depends on B).
        {topology.critical_paths && topology.critical_paths.length > 0 && (
          <span className="ml-2 font-mono text-indigo-300/80">
            Longest path: {topology.critical_paths[0].join(' → ')}
          </span>
        )}
      </p>
    </div>
  )
}
