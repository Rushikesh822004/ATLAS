import React, { useMemo } from 'react'
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  Node,
  Edge,
  MarkerType,
} from 'reactflow'
import 'reactflow/dist/style.css'
import { Server, Database, Shield, Network, AlertTriangle } from 'lucide-react'
import { cn } from '@/utils'
import type { GraphTopology } from '@/types'

interface DependencyGraphViewProps {
  topology: GraphTopology | null
  highlightedBlastRadius?: string[]
}

const CATEGORY_COLORS: Record<string, { border: string; bg: string; icon: any }> = {
  compute: { border: 'border-blue-500', bg: 'bg-blue-950/80', icon: Server },
  database: { border: 'border-purple-500', bg: 'bg-purple-950/80', icon: Database },
  network: { border: 'border-emerald-500', bg: 'bg-emerald-950/80', icon: Network },
  security: { border: 'border-amber-500', bg: 'bg-amber-950/80', icon: Shield },
  other: { border: 'border-gray-600', bg: 'bg-gray-900', icon: Server },
}

export function DependencyGraphView({ topology, highlightedBlastRadius = [] }: DependencyGraphViewProps) {
  const { nodes, edges } = useMemo(() => {
    if (!topology || !topology.nodes || topology.nodes.length === 0) {
      return { nodes: [], edges: [] }
    }

    const flowNodes: Node[] = topology.nodes.map((node, index) => {
      const isBlastTarget = highlightedBlastRadius.includes(node.id)
      const config = CATEGORY_COLORS[node.category] || CATEGORY_COLORS.other
      const Icon = config.icon

      // Simple grid positioning layout
      const row = Math.floor(index / 3)
      const col = index % 3
      const x = col * 260 + 50
      const y = row * 160 + 50

      return {
        id: node.id,
        position: { x, y },
        data: {
          label: (
            <div className={cn(
              'px-3 py-2 rounded-lg border text-left transition-all shadow-md',
              config.border,
              config.bg,
              isBlastTarget ? 'ring-2 ring-red-500 ring-offset-2 ring-offset-gray-950 animate-pulse' : '',
              node.is_spof ? 'border-dashed border-red-400' : ''
            )}>
              <div className="flex items-center gap-2 mb-1">
                <Icon className="w-3.5 h-3.5 text-gray-300" />
                <span className="text-[11px] font-mono text-gray-300 truncate max-w-[150px]">{node.id}</span>
              </div>
              <div className="flex items-center gap-1.5 mt-1">
                <span className="text-[9px] uppercase px-1 py-0.5 rounded bg-gray-800 text-gray-400">{node.type}</span>
                {node.is_spof && (
                  <span className="text-[9px] px-1 py-0.5 rounded bg-red-900/60 text-red-300 font-semibold flex items-center gap-0.5">
                    <AlertTriangle className="w-2.5 h-2.5" /> SPOF
                  </span>
                )}
                {node.is_destructive && (
                  <span className="text-[9px] px-1 py-0.5 rounded bg-orange-900/60 text-orange-300">
                    DESTRUCTIVE
                  </span>
                )}
              </div>
            </div>
          ),
        },
      }
    })

    const flowEdges: Edge[] = (topology.edges || []).map((edge) => ({
      id: edge.id,
      source: edge.source,
      target: edge.target,
      animated: true,
      style: { stroke: '#6366f1', strokeWidth: 1.5 },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: '#6366f1',
      },
    }))

    return { nodes: flowNodes, edges: flowEdges }
  }, [topology, highlightedBlastRadius])

  if (!topology || nodes.length === 0) {
    return (
      <div className="atlas-card p-12 text-center text-gray-500">
        <Network className="w-8 h-8 mx-auto mb-2 text-gray-600" />
        <p className="text-xs">No graph topology data available for this view.</p>
      </div>
    )
  }

  return (
    <div className="w-full h-[450px] bg-gray-950 rounded-xl border border-gray-800 overflow-hidden relative">
      <ReactFlow nodes={nodes} edges={edges} fitView>
        <Background color="#1f2937" gap={16} />
        <Controls className="bg-gray-900 border border-gray-800 text-gray-200" />
        <MiniMap
          nodeColor={(n) => (n.id in highlightedBlastRadius ? '#ef4444' : '#6366f1')}
          className="bg-gray-900 border border-gray-800 rounded-lg"
        />
      </ReactFlow>
    </div>
  )
}

