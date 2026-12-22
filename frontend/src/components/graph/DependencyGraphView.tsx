import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import ReactFlow, {
  Background,
  BaseEdge,
  Controls,
  Edge,
  EdgeLabelRenderer,
  EdgeProps,
  EdgeTypes,
  getSmoothStepPath,
  Handle,
  MarkerType,
  MiniMap,
  Node,
  NodeProps,
  NodeTypes,
  Position,
  ReactFlowInstance,
  ReactFlowProvider,
} from 'reactflow'
import 'reactflow/dist/style.css'
import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowRight,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  Cloud,
  Cpu,
  Database,
  Eye,
  EyeOff,
  GitFork,
  Globe,
  HardDrive,
  Info,
  KeyRound,
  Layers,
  Maximize2,
  Minimize2,
  Network,
  RotateCcw,
  Scan,
  Search,
  Server,
  Shield,
  ShieldCheck,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react'
import { cn } from '@/utils'
import type { GraphEdge, GraphNode, GraphTopology } from '@/types'

const CARD_WIDTH = 286
const CARD_HEIGHT_EST = 122

interface DependencyGraphViewProps {
  topology: GraphTopology | null
  highlightedBlastRadius?: string[]
  spofBadgeLabel?: string
  spofBadgeTooltip?: string
  onNodeSelect?: (node: GraphNode | null) => void
}

interface ResourceVisualStyle {
  border: string
  accent: string
  bg: string
  badge: string
  icon: typeof Server
  roleLabel: string
}

const CATEGORY_STYLES: Record<string, ResourceVisualStyle> = {
  compute: {
    border: 'border-blue-500/75',
    accent: 'bg-blue-500',
    bg: 'bg-slate-900/95',
    badge: 'bg-blue-500/15 text-blue-300 border-blue-500/35',
    icon: Cpu,
    roleLabel: 'Compute',
  },
  database: {
    border: 'border-purple-500/75',
    accent: 'bg-purple-500',
    bg: 'bg-slate-900/95',
    badge: 'bg-purple-500/15 text-purple-300 border-purple-500/35',
    icon: Database,
    roleLabel: 'Database',
  },
  network: {
    border: 'border-emerald-500/75',
    accent: 'bg-emerald-500',
    bg: 'bg-slate-900/95',
    badge: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
    icon: Network,
    roleLabel: 'Network',
  },
  security: {
    border: 'border-amber-500/75',
    accent: 'bg-amber-500',
    bg: 'bg-slate-900/95',
    badge: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
    icon: Shield,
    roleLabel: 'Security',
  },
  load_balancer: {
    border: 'border-cyan-500/75',
    accent: 'bg-cyan-500',
    bg: 'bg-slate-900/95',
    badge: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/35',
    icon: GitFork,
    roleLabel: 'Load Balancer',
  },
  storage: {
    border: 'border-teal-500/75',
    accent: 'bg-teal-500',
    bg: 'bg-slate-900/95',
    badge: 'bg-teal-500/15 text-teal-300 border-teal-500/35',
    icon: HardDrive,
    roleLabel: 'Storage',
  },
  other: {
    border: 'border-slate-600/80',
    accent: 'bg-slate-500',
    bg: 'bg-slate-900/95',
    badge: 'bg-slate-700/40 text-slate-300 border-slate-600/50',
    icon: Server,
    roleLabel: 'Resource',
  },
}

function getResourceVisualStyle(type: string, category: string, isStandaloneRole: boolean): ResourceVisualStyle {
  const base = CATEGORY_STYLES[category] || CATEGORY_STYLES.other
  if (isStandaloneRole || type === 'aws_iam_role' || type === 'aws_iam_policy') {
    return { ...base, border: 'border-amber-500/60', accent: 'bg-amber-400', icon: KeyRound }
  }
  switch (type) {
    case 'aws_vpc':
      return { ...base, border: 'border-emerald-400/90', accent: 'bg-emerald-400', icon: Cloud }
    case 'aws_subnet':
      return { ...base, border: 'border-teal-400/80', accent: 'bg-teal-400', icon: Layers }
    case 'aws_internet_gateway':
      return { ...base, border: 'border-cyan-400/80', accent: 'bg-cyan-400', icon: Globe }
    case 'aws_route_table':
      return { ...base, border: 'border-sky-400/80', accent: 'bg-sky-400', icon: GitFork }
    case 'aws_network_acl':
      return { ...base, border: 'border-amber-400/80', accent: 'bg-amber-400', icon: ShieldCheck }
    case 'aws_security_group':
      return { ...base, border: 'border-orange-400/85', accent: 'bg-orange-400', icon: Shield }
    case 'aws_s3_bucket':
      return { ...base, icon: HardDrive }
    default:
      return base
  }
}

const TIER_BY_TYPE: Record<string, number> = {
  aws_vpc: 0,
  aws_subnet: 1,
  aws_internet_gateway: 2,
  aws_nat_gateway: 2,
  aws_network_acl: 2,
  aws_security_group: 2,
  aws_db_subnet_group: 2,
  aws_lb: 2,
  aws_alb: 2,
  aws_route_table: 3,
  aws_lb_target_group: 3,
  aws_lb_listener: 3,
  aws_network_interface: 3,
  aws_instance: 4,
  aws_autoscaling_group: 4,
  aws_ecs_service: 4,
  aws_lambda_function: 4,
  aws_rds_instance: 4,
  aws_rds_cluster: 4,
  aws_elasticache_cluster: 4,
  aws_s3_bucket: 4,
  aws_iam_role: 4,
}

function getBaseTier(type: string): number {
  return TIER_BY_TYPE[type] ?? 4
}

function displayResourceName(node: GraphNode): string {
  if (node.resource_name && node.resource_name.trim()) return node.resource_name.trim()
  const parts = node.id.split('.')
  return parts.length > 1 ? parts.slice(1).join('.') : node.id
}

/** Insert zero-width word-break points at PascalCase and separator boundaries so long AWS names wrap cleanly. */
function formatWordWrappedName(name: string): string {
  return name
    .replace(/([a-z0-9])([A-Z])/g, '$1\u200B$2')
    .replace(/([A-Z]+)([A-Z][a-z])/g, '$1\u200B$2')
    .replace(/([_-])/g, '$1\u200B')
}

export function computeTopologicalLayout(
  visibleNodes: GraphNode[],
  visibleEdges: { source: string; target: string }[]
): {
  positions: Record<string, { x: number; y: number }>
  standaloneRoleIds: Set<string>
  rowByNodeId: Record<string, number>
} {
  const degreeMap = new Map<string, number>()
  const upstreamByNode = new Map<string, string[]>()
  const downstreamCountByNode = new Map<string, number>()

  for (const n of visibleNodes) {
    degreeMap.set(n.id, 0)
    upstreamByNode.set(n.id, [])
    downstreamCountByNode.set(n.id, 0)
  }
  for (const e of visibleEdges) {
    degreeMap.set(e.source, (degreeMap.get(e.source) || 0) + 1)
    degreeMap.set(e.target, (degreeMap.get(e.target) || 0) + 1)
    upstreamByNode.get(e.source)?.push(e.target)
    downstreamCountByNode.set(e.target, (downstreamCountByNode.get(e.target) || 0) + 1)
  }

  const standaloneRoleIds = new Set<string>(
    visibleNodes
      .filter((n) => n.type === 'aws_iam_role' && (degreeMap.get(n.id) || 0) === 0)
      .map((n) => n.id)
  )

  const infraNodes = visibleNodes.filter((n) => !standaloneRoleIds.has(n.id))
  const standaloneRoles = visibleNodes.filter((n) => standaloneRoleIds.has(n.id))

  // Compute dependency-aware tiers so dependents always stay below targets
  const tierMap = new Map<string, number>()
  for (const node of infraNodes) {
    tierMap.set(node.id, getBaseTier(node.type))
  }
  for (let pass = 0; pass < 5; pass++) {
    for (const node of infraNodes) {
      const ups = upstreamByNode.get(node.id) || []
      let current = tierMap.get(node.id) ?? 0
      for (const up of ups) {
        if (tierMap.has(up)) {
          current = Math.max(current, Math.min(6, (tierMap.get(up) ?? 0) + 1))
        }
      }
      tierMap.set(node.id, current)
    }
  }

  // Collapse empty tiers into contiguous visual rows to avoid vertical gaps
  const uniqueTiers = Array.from(new Set(infraNodes.map((n) => tierMap.get(n.id) ?? 0))).sort((a, b) => a - b)
  const rowMap = new Map<number, number>()
  uniqueTiers.forEach((t, idx) => rowMap.set(t, idx))

  const rowBuckets = new Map<number, GraphNode[]>()
  const rowByNodeId: Record<string, number> = {}
  for (const node of infraNodes) {
    const visualRow = rowMap.get(tierMap.get(node.id) ?? 0) ?? 0
    rowByNodeId[node.id] = visualRow
    if (!rowBuckets.has(visualRow)) rowBuckets.set(visualRow, [])
    rowBuckets.get(visualRow)!.push(node)
  }

  const nodeById = new Map(infraNodes.map((n) => [n.id, n]))
  const positions: Record<string, { x: number; y: number }> = {}
  const X_STEP = 342
  const Y_STEP = 186
  const maxNodesInRow = Math.max(1, ...Array.from(rowBuckets.values()).map((arr) => arr.length))
  const infraSpanWidth = Math.max(maxNodesInRow, 1) * X_STEP

  const typeWeight = (t: string): number => {
    if (t === 'aws_internet_gateway' || t === 'aws_nat_gateway') return 0
    if (t === 'aws_route_table') return 1
    if (t === 'aws_subnet') return 2
    if (t === 'aws_network_acl') return 3
    if (t === 'aws_security_group') return 4
    return 5
  }

  const sortedRows = Array.from(rowBuckets.keys()).sort((a, b) => a - b)
  for (const rowIdx of sortedRows) {
    const rowNodes = rowBuckets.get(rowIdx) || []
    rowNodes.sort((a, b) => {
      // Align children under their most specific non-VPC upstream targets when present
      const preferredParentX = (n: GraphNode): number | null => {
        const ups = upstreamByNode.get(n.id) || []
        const nonVpc = ups.filter((u) => nodeById.get(u)?.type !== 'aws_vpc')
        const targets = nonVpc.length > 0 ? nonVpc : ups
        const xs = targets
          .map((u) => positions[u]?.x)
          .filter((v): v is number => typeof v === 'number')
        if (xs.length === 0) return null
        return xs.reduce((acc, v) => acc + v, 0) / xs.length
      }
      const pa = preferredParentX(a)
      const pb = preferredParentX(b)
      if (pa !== null && pb !== null && Math.abs(pa - pb) > 12) return pa - pb
      const wa = typeWeight(a.type)
      const wb = typeWeight(b.type)
      if (wa !== wb) return wa - wb
      return a.id.localeCompare(b.id)
    })

    // Keep single child aligned directly under its specific non-VPC parent (e.g. RTB directly below IGW)
    if (rowNodes.length === 1 && rowIdx > 0) {
      const only = rowNodes[0]
      const ups = upstreamByNode.get(only.id) || []
      const nonVpcTargets = ups
        .filter((u) => nodeById.get(u)?.type !== 'aws_vpc')
        .map((u) => positions[u]?.x)
        .filter((v): v is number => typeof v === 'number')
      if (nonVpcTargets.length > 0) {
        const avgX = Math.round(nonVpcTargets.reduce((acc, v) => acc + v, 0) / nonVpcTargets.length)
        positions[only.id] = { x: avgX, y: 36 + rowIdx * Y_STEP }
        continue
      }
    }

    const rowWidth = (rowNodes.length - 1) * X_STEP + CARD_WIDTH
    const totalCenterWidth = (Math.max(1, maxNodesInRow) - 1) * X_STEP + CARD_WIDTH
    const startX = Math.max(40, 40 + Math.round((totalCenterWidth - rowWidth) / 2))
    rowNodes.forEach((node, idx) => {
      positions[node.id] = {
        x: startX + idx * X_STEP,
        y: 36 + rowIdx * Y_STEP,
      }
    })
  }

  // Fallback support when standalone IAM roles are passed into computeTopologicalLayout directly
  if (standaloneRoles.length > 0) {
    standaloneRoles.sort((a, b) => a.id.localeCompare(b.id))
    const laneStartX = infraNodes.length > 0 ? infraSpanWidth + 120 : 40
    const roleCols = standaloneRoles.length > 6 ? 2 : 1
    standaloneRoles.forEach((node, idx) => {
      const col = idx % roleCols
      const row = Math.floor(idx / roleCols)
      positions[node.id] = {
        x: laneStartX + col * 290,
        y: 36 + row * 126,
      }
    })
  }

  return { positions, standaloneRoleIds, rowByNodeId }
}

interface ArchitectureNodeData {
  node: GraphNode
  readableName: string
  isStandaloneRole: boolean
  isSelected: boolean
  isBlastTarget: boolean
  hasFocus: boolean
  isNeighbor: boolean
  downstreamCount: number
  spofBadgeLabel?: string
  spofBadgeTooltip?: string
}

function ArchitectureNodeCard({ data }: NodeProps<ArchitectureNodeData>) {
  const {
    node,
    readableName,
    isStandaloneRole,
    isSelected,
    isBlastTarget,
    hasFocus,
    isNeighbor,
    downstreamCount,
    spofBadgeLabel,
    spofBadgeTooltip,
  } = data

  const visual = getResourceVisualStyle(node.type, node.category, isStandaloneRole)
  const Icon = visual.icon

  return (
    <div
      style={{ width: CARD_WIDTH }}
      className={cn(
        'relative overflow-hidden rounded-xl border text-left transition-all shadow-xl select-none flex flex-col justify-between',
        node.is_spof ? 'min-h-[138px]' : 'min-h-[116px]',
        visual.border,
        visual.bg,
        node.is_spof ? 'border-amber-400/90 ring-1 ring-amber-400/40' : '',
        isSelected ? 'ring-2 ring-amber-400 ring-offset-2 ring-offset-gray-950 scale-[1.03]' : '',
        !isSelected && hasFocus && isNeighbor ? 'ring-1 ring-indigo-400/80' : '',
        !isSelected && isBlastTarget ? 'ring-2 ring-red-500 ring-offset-1 ring-offset-gray-950' : '',
        hasFocus && !isNeighbor ? 'opacity-25' : 'opacity-100'
      )}
      data-testid={`graph-node-${node.id}`}
      title={`${node.id}${node.resource_id ? ` (${node.resource_id})` : ''}`}
    >
      <Handle
        type="source"
        position={Position.Top}
        className="!w-2.5 !h-2.5 !bg-blue-400 !border-2 !border-gray-950"
      />
      <Handle
        id="source-left"
        type="source"
        position={Position.Left}
        style={{ top: '54%' }}
        className="!w-2 !h-2 !bg-blue-400/85 !border !border-gray-950"
      />
      <Handle
        id="target-bl"
        type="target"
        position={Position.Bottom}
        style={{ left: '22%' }}
        className="!w-2 !h-2 !bg-emerald-400/90 !border !border-gray-950"
      />
      <Handle
        type="target"
        position={Position.Bottom}
        style={{ left: '50%' }}
        className="!w-2.5 !h-2.5 !bg-emerald-400 !border-2 !border-gray-950"
      />
      <Handle
        id="target-br"
        type="target"
        position={Position.Bottom}
        style={{ left: '78%' }}
        className="!w-2 !h-2 !bg-emerald-400/90 !border !border-gray-950"
      />
      <Handle
        id="target-left"
        type="target"
        position={Position.Left}
        style={{ top: '58%' }}
        className="!w-2.5 !h-2.5 !bg-emerald-400 !border-2 !border-gray-950"
      />
      <Handle
        id="target-right"
        type="target"
        position={Position.Right}
        style={{ top: '58%' }}
        className="!w-2.5 !h-2.5 !bg-emerald-400 !border-2 !border-gray-950"
      />

      {/* Left Category Accent Bar */}
      <div className={cn('absolute inset-y-0 left-0 w-1.5', visual.accent)} />

      {/* Prominent Chokepoint Banner when is_spof */}
      {node.is_spof && (
        <div
          className="pl-3.5 pr-3 py-1 bg-amber-500/20 border-b border-amber-400/50 flex items-center justify-between gap-2"
          title={spofBadgeTooltip || node.criticality_reason || 'Topological articulation point'}
        >
          <span className="text-[11px] font-bold tracking-wide text-amber-200 flex items-center gap-1">
            <AlertTriangle className="w-3.5 h-3.5 text-amber-300 flex-shrink-0" />
            {spofBadgeLabel || 'POTENTIAL CHOKEPOINT'}
          </span>
          {downstreamCount > 0 && (
            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-amber-950/80 text-amber-300 border border-amber-500/40">
              {downstreamCount} deps
            </span>
          )}
        </div>
      )}

      <div className="pl-4 pr-3 py-3 space-y-2 flex-1 flex flex-col justify-between">
        <div className="flex items-start gap-2.5 min-w-0">
          <div className={cn('p-2 rounded-lg border flex-shrink-0', visual.badge)}>
            <Icon className="w-4 h-4" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-bold text-white leading-snug break-words" title={readableName}>
              {formatWordWrappedName(readableName)}
            </div>
            <div
              className="text-xs font-mono text-slate-300 truncate mt-0.5"
              title={node.resource_id || node.id}
            >
              {node.resource_id && node.resource_id !== readableName
                ? node.resource_id
                : `${visual.roleLabel} · ${node.action === 'no-op' ? 'Live Resource' : node.action}`}
            </div>
          </div>
        </div>

        {/* Metadata Badges */}
        <div className="flex items-center flex-wrap gap-1.5 pt-0.5">
          <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-gray-800/95 text-gray-200 border border-gray-700/80">
            {node.type}
          </span>
          {node.type === 'aws_vpc' && (
            <span className="text-[10px] uppercase px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 font-bold">
              VPC Root
            </span>
          )}
          {node.is_critical && !node.is_spof && (
            <span className="text-[10px] uppercase px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/35 font-semibold">
              Critical
            </span>
          )}
          {node.action && node.action !== 'no-op' && (
            <span
              className={cn('text-[10px] uppercase px-2 py-0.5 rounded font-semibold', {
                'bg-red-900/60 text-red-300': node.action === 'delete',
                'bg-orange-900/60 text-orange-300': node.action === 'replace',
                'bg-emerald-900/60 text-emerald-300': node.action === 'create',
                'bg-blue-900/60 text-blue-300': node.action === 'update',
              })}
            >
              {node.action}
            </span>
          )}
        </div>
      </div>
    </div>
  )
}

interface ArchitectureEdgeData {
  compactLabel: string
  corridorX?: number
  sideEntry?: 'left' | 'right'
  exitLeft?: boolean
  laneIndex: number
  labelRatio: number
  isHighlighted: boolean
  isInferred: boolean
}

function buildDetourPath(
  sx: number,
  sy: number,
  tx: number,
  ty: number,
  corridorX: number,
  laneIndex: number,
  sideEntry?: 'left' | 'right',
  exitLeft?: boolean,
  labelRatio = 0.5
): { path: string; labelX: number; labelY: number } {
  const r = 8

  // Direct side-gutter entry into target-left / target-right port
  if (sideEntry) {
    const startDrop = exitLeft ? 0 : 18 + laneIndex * 8
    const y1 = exitLeft ? sy : sy - startDrop
    const targetEntryY = ty + (laneIndex === 0 ? -6 : 6)

    const points: [number, number][] = exitLeft
      ? [
          [sx, sy],
          [corridorX, sy],
          [corridorX, targetEntryY],
          [tx, targetEntryY],
        ]
      : [
          [sx, sy],
          [sx, y1],
          [corridorX, y1],
          [corridorX, targetEntryY],
          [tx, targetEntryY],
        ]

    const path = roundedPolylinePath(points, r)
    return {
      path,
      labelX: corridorX,
      labelY: Math.round(y1 + (targetEntryY - y1) * labelRatio),
    }
  }

  // Corridor bypass rising between columns to bottom port of target
  const stepOut = 20 + laneIndex * 10
  const y1 = sy - stepOut
  const y2 = ty + stepOut
  const path = roundedPolylinePath(
    [
      [sx, sy],
      [sx, y1],
      [corridorX, y1],
      [corridorX, y2],
      [tx, y2],
      [tx, ty],
    ],
    r
  )

  return {
    path,
    labelX: corridorX,
    labelY: Math.round(y1 + (y2 - y1) * labelRatio),
  }
}

function roundedPolylinePath(pts: [number, number][], radius: number): string {
  if (pts.length < 2) return ''
  let d = `M ${pts[0][0]} ${pts[0][1]}`
  for (let i = 1; i < pts.length - 1; i++) {
    const [xPrev, yPrev] = pts[i - 1]
    const [xCurr, yCurr] = pts[i]
    const [xNext, yNext] = pts[i + 1]
    const d1x = xCurr - xPrev
    const d1y = yCurr - yPrev
    const d2x = xNext - xCurr
    const d2y = yNext - yCurr
    const len1 = Math.hypot(d1x, d1y)
    const len2 = Math.hypot(d2x, d2y)
    if (len1 < 1 || len2 < 1) {
      d += ` L ${xCurr} ${yCurr}`
      continue
    }
    const r = Math.min(radius, len1 / 2.2, len2 / 2.2)
    const sx = xCurr - (d1x / len1) * r
    const sy = yCurr - (d1y / len1) * r
    const ex = xCurr + (d2x / len2) * r
    const ey = yCurr + (d2y / len2) * r
    d += ` L ${sx} ${sy} Q ${xCurr} ${yCurr} ${ex} ${ey}`
  }
  const last = pts[pts.length - 1]
  d += ` L ${last[0]} ${last[1]}`
  return d
}

function ArchitectureEdgePath({
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  markerEnd,
  style,
  data,
  selected,
}: EdgeProps<ArchitectureEdgeData>) {
  let edgePath = ''
  let labelX = (sourceX + targetX) / 2
  let labelY = (sourceY + targetY) / 2

  if (typeof data?.corridorX === 'number') {
    const res = buildDetourPath(
      sourceX,
      sourceY,
      targetX,
      targetY,
      data.corridorX,
      data.laneIndex || 0,
      data.sideEntry,
      data.exitLeft,
      data.labelRatio ?? 0.5
    )
    edgePath = res.path
    labelX = res.labelX
    labelY = res.labelY
  } else {
    const dy = sourceY - targetY
    const laneOffset = 18 + (data?.laneIndex || 0) * 14
    const stepPos = Math.max(0.24, Math.min(0.76, data?.labelRatio ?? 0.5))
    const [path, lx, ly] = getSmoothStepPath({
      sourceX,
      sourceY,
      sourcePosition,
      targetX,
      targetY,
      targetPosition,
      borderRadius: 16,
      offset: laneOffset,
      centerY: targetY + dy * stepPos,
    })
    edgePath = path
    // Offset pill smoothly along horizontal or staggered leg to prevent sibling label collisions
    labelX = lx
    labelY = ly
  }

  const showPill = Boolean(data?.isHighlighted || selected)

  return (
    <>
      <BaseEdge path={edgePath} markerEnd={markerEnd} style={style} interactionWidth={24} />
      {data?.compactLabel && (
        <EdgeLabelRenderer>
          <div
            style={{
              position: 'absolute',
              transform: `translate(-50%, -50%) translate(${labelX}px,${labelY}px)`,
              pointerEvents: 'none',
            }}
            className={cn(
              'px-2 py-0.5 rounded-md font-mono text-[10.5px] border shadow-md transition-opacity whitespace-nowrap',
              showPill
                ? 'bg-gray-900 text-amber-200 border-amber-400/80 opacity-100 font-bold z-20'
                : data.isInferred
                ? 'bg-slate-950/95 text-purple-200 border-purple-500/50 opacity-90'
                : 'bg-slate-950/95 text-slate-200 border-slate-700/90 opacity-90'
            )}
          >
            {data.compactLabel}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  )
}

const NODE_TYPES: NodeTypes = { archNode: ArchitectureNodeCard }
const EDGE_TYPES: EdgeTypes = { archEdge: ArchitectureEdgePath }

function DependencyGraphInner({
  topology,
  highlightedBlastRadius = [],
  spofBadgeLabel,
  spofBadgeTooltip,
  onNodeSelect,
}: DependencyGraphViewProps) {
  const [searchQuery, setSearchQuery] = useState('')
  const [categoryFilter, setCategoryFilter] = useState<string>('all')
  const [typeFilter, setTypeFilter] = useState<string>('all')
  const [showInferred, setShowInferred] = useState(true)
  const [showStandaloneIam, setShowStandaloneIam] = useState(true)
  const [iamCollapsed, setIamCollapsed] = useState(false)
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null)
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null)
  const [isFullscreen, setIsFullscreen] = useState(false)
  const [dragOverrides, setDragOverrides] = useState<Record<string, { x: number; y: number }>>({})
  const [layoutVersion, setLayoutVersion] = useState(0)
  const [currentZoom, setCurrentZoom] = useState(1)
  const [rfInstance, setRfInstance] = useState<ReactFlowInstance | null>(null)
  const canvasWrapRef = useRef<HTMLDivElement | null>(null)

  const allNodes = topology?.nodes || []
  const allEdges = topology?.edges || []

  // Identify standalone IAM roles globally on the active topology
  const globalStandaloneRoleIds = useMemo(() => {
    const deg = new Map<string, number>()
    for (const n of allNodes) deg.set(n.id, 0)
    for (const e of allEdges) {
      deg.set(e.source, (deg.get(e.source) || 0) + 1)
      deg.set(e.target, (deg.get(e.target) || 0) + 1)
    }
    return new Set(
      allNodes
        .filter((n) => n.type === 'aws_iam_role' && (deg.get(n.id) || 0) === 0)
        .map((n) => n.id)
    )
  }, [allNodes, allEdges])

  const selectedNode = useMemo(() => {
    const found = allNodes.find((n) => n.id === selectedNodeId)
    if (!found) return null
    const computedUpstream = allEdges.filter((e) => e.source === found.id).map((e) => e.target)
    const computedDownstream = allEdges.filter((e) => e.target === found.id).map((e) => e.source)
    return {
      ...found,
      upstream:
        found.upstream && found.upstream.length > 0 ? found.upstream : Array.from(new Set(computedUpstream)).sort(),
      downstream:
        found.downstream && found.downstream.length > 0
          ? found.downstream
          : Array.from(new Set(computedDownstream)).sort(),
    }
  }, [allNodes, allEdges, selectedNodeId])

  const selectedEdge: GraphEdge | null = useMemo(
    () => allEdges.find((e) => e.id === selectedEdgeId) || null,
    [allEdges, selectedEdgeId]
  )

  const selectedHighlightSet = useMemo(() => {
    const set = new Set<string>()
    if (selectedNodeId) {
      set.add(selectedNodeId)
      for (const e of allEdges) {
        if (e.source === selectedNodeId) set.add(e.target)
        if (e.target === selectedNodeId) set.add(e.source)
      }
    }
    if (selectedEdge) {
      set.add(selectedEdge.source)
      set.add(selectedEdge.target)
    }
    return set
  }, [allEdges, selectedNodeId, selectedEdge])

  const categories = useMemo(
    () => Array.from(new Set(allNodes.map((n) => n.category))).sort(),
    [allNodes]
  )

  const resourceTypes = useMemo(() => {
    const counts = new Map<string, number>()
    for (const n of allNodes) {
      counts.set(n.type, (counts.get(n.type) || 0) + 1)
    }
    return Array.from(counts.entries()).sort((a, b) => a[0].localeCompare(b[0]))
  }, [allNodes])

  const edgeCounts = useMemo(() => {
    const explicit = topology?.explicit_relationships_count ?? allEdges.filter((e) => !e.is_inferred).length
    const inferred = topology?.inferred_relationships_count ?? allEdges.filter((e) => e.is_inferred).length
    return { explicit, inferred }
  }, [topology, allEdges])

  // Split filtered visible resources into Network Infrastructure (canvas) vs Standalone IAM Resources (collapsible side section)
  const { canvasNodes, canvasEdges, standaloneIamNodes } = useMemo(() => {
    if (!topology || allNodes.length === 0) {
      return { canvasNodes: [] as Node[], canvasEdges: [] as Edge[], standaloneIamNodes: [] as GraphNode[] }
    }

    const q = searchQuery.trim().toLowerCase()
    const matchesFilter = (node: GraphNode) => {
      if (!showStandaloneIam && globalStandaloneRoleIds.has(node.id)) return false
      if (categoryFilter !== 'all' && node.category !== categoryFilter) return false
      if (typeFilter !== 'all' && node.type !== typeFilter) return false
      if (
        q &&
        !node.id.toLowerCase().includes(q) &&
        !node.type.toLowerCase().includes(q) &&
        !(node.resource_name || '').toLowerCase().includes(q) &&
        !(node.resource_id || '').toLowerCase().includes(q)
      ) {
        return false
      }
      return true
    }

    const filteredNodes = allNodes.filter(matchesFilter)
    const infraRawNodes = filteredNodes.filter((n) => !globalStandaloneRoleIds.has(n.id))
    const iamRawNodes = filteredNodes.filter((n) => globalStandaloneRoleIds.has(n.id))

    const infraIds = new Set(infraRawNodes.map((n) => n.id))
    const visibleRawEdges = allEdges.filter((edge) => {
      if (!infraIds.has(edge.source) || !infraIds.has(edge.target)) return false
      if (!showInferred && edge.is_inferred) return false
      return true
    })

    const { positions, rowByNodeId } = computeTopologicalLayout(infraRawNodes, visibleRawEdges)
    const resolvedPos = new Map<string, { x: number; y: number }>()
    for (const n of infraRawNodes) {
      resolvedPos.set(n.id, dragOverrides[n.id] || positions[n.id] || { x: 40, y: 40 })
    }

    const downstreamCounts = new Map<string, number>()
    for (const e of visibleRawEdges) {
      downstreamCounts.set(e.target, (downstreamCounts.get(e.target) || 0) + 1)
    }

    const hasFocus = Boolean(selectedNodeId || selectedEdgeId)

    const flowNodes: Node[] = infraRawNodes.map((node) => {
      const isBlastTarget = highlightedBlastRadius.includes(node.id)
      const isSelected = node.id === selectedNodeId
      const isNeighbor = hasFocus ? selectedHighlightSet.has(node.id) : true

      return {
        id: node.id,
        type: 'archNode',
        position: resolvedPos.get(node.id) || { x: 40, y: 40 },
        sourcePosition: Position.Top,
        targetPosition: Position.Bottom,
        draggable: true,
        data: {
          node,
          readableName: displayResourceName(node),
          isStandaloneRole: false,
          isSelected,
          isBlastTarget,
          hasFocus,
          isNeighbor,
          downstreamCount: downstreamCounts.get(node.id) || 0,
          spofBadgeLabel,
          spofBadgeTooltip,
        } satisfies ArchitectureNodeData,
      }
    })

    // Compute collision-free corridor routes for skip-tier edges
    const xs = Array.from(resolvedPos.values()).map((p) => p.x)
    const minInfraX = xs.length > 0 ? Math.min(...xs) : 40
    const maxInfraRight = xs.length > 0 ? Math.max(...xs) + CARD_WIDTH : 40 + CARD_WIDTH

    let leftLane = 0
    let rightLane = 0
    let centerLane = 0
    const targetFanCount = new Map<string, number>()

    const flowEdges: Edge[] = visibleRawEdges.map((edge) => {
      const isInferred = Boolean(edge.is_inferred)
      const isNodeIncident = selectedNodeId
        ? edge.source === selectedNodeId || edge.target === selectedNodeId
        : false
      const isEdgeSelected = edge.id === selectedEdgeId
      const isHighlighted = isNodeIncident || isEdgeSelected
      const isUpstream = selectedNodeId ? edge.source === selectedNodeId : false
      const edgeColor = isEdgeSelected
        ? '#fbbf24'
        : isNodeIncident
          ? isUpstream
            ? '#38bdf8'
            : '#fb923c'
          : isInferred
            ? '#c084fc'
            : '#60a5fa'

      const compactLabel = isInferred ? 'Inferred' : edge.source_field || edge.label || 'Explicit'

      const sPos = resolvedPos.get(edge.source)
      const tPos = resolvedPos.get(edge.target)
      const sRow = rowByNodeId[edge.source] ?? 0
      const tRow = rowByNodeId[edge.target] ?? 0

      let corridorX: number | undefined
      let laneIndex = 0
      let sideEntry: 'left' | 'right' | undefined
      let exitLeft = false
      let labelRatio = 0.5
      let sourceHandle: string | undefined
      let targetHandle: string | undefined

      if (sPos && tPos && sRow - tRow >= 2) {
        const sCenter = sPos.x + CARD_WIDTH / 2
        const tCenter = tPos.x + CARD_WIDTH / 2
        const hasIntermediateBlocker = infraRawNodes.some((candidate) => {
          if (candidate.id === edge.source || candidate.id === edge.target) return false
          const cRow = rowByNodeId[candidate.id] ?? 0
          if (!(cRow > tRow && cRow < sRow)) return false
          const cPos = resolvedPos.get(candidate.id)
          if (!cPos) return false
          const minBand = Math.min(sCenter, tCenter) - 45
          const maxBand = Math.max(sCenter, tCenter) + 45
          return cPos.x + CARD_WIDTH >= minBand && cPos.x <= maxBand
        })

        if (hasIntermediateBlocker) {
          if (sPos.x <= minInfraX + 24) {
            laneIndex = leftLane++
            corridorX = minInfraX - 30 - laneIndex * 24
            sideEntry = 'left'
            targetHandle = 'target-left'
            // Lower stacked nodes exit directly from left side to avoid crossing top sibling edges
            if (sRow - tRow >= 3) {
              exitLeft = true
              sourceHandle = 'source-left'
            }
            labelRatio = laneIndex === 0 ? 0.34 : 0.68
          } else if (sPos.x + CARD_WIDTH >= maxInfraRight - 24) {
            laneIndex = rightLane++
            corridorX = maxInfraRight + 32 + laneIndex * 24
            sideEntry = 'right'
            targetHandle = 'target-right'
            labelRatio = 0.45
          } else {
            laneIndex = centerLane++
            // Thread straight up the center of the 56px vertical gap between adjacent columns
            corridorX = sPos.x + CARD_WIDTH + 28 + laneIndex * 18
            targetHandle = 'target-br'
            labelRatio = 0.48
          }
        }
      } else if (sPos && tPos) {
        // Fan adjacent-tier horizontal labels & entry ports so sibling edges stay legible
        const dx = sPos.x - tPos.x
        const fanIdx = targetFanCount.get(edge.target) || 0
        targetFanCount.set(edge.target, fanIdx + 1)
        laneIndex = fanIdx % 3
        if (dx < -120) {
          targetHandle = 'target-bl'
          labelRatio = 0.36
        } else if (dx > 120) {
          targetHandle = 'target-br'
          labelRatio = 0.64
        } else {
          labelRatio = 0.5
        }
      }

      return {
        id: edge.id,
        source: edge.source,
        target: edge.target,
        sourceHandle,
        targetHandle,
        type: 'archEdge',
        animated: false,
        data: {
          compactLabel,
          corridorX,
          sideEntry,
          exitLeft,
          laneIndex,
          labelRatio,
          isHighlighted,
          isInferred,
        } satisfies ArchitectureEdgeData,
        style: {
          stroke: edgeColor,
          strokeWidth: isHighlighted ? 3 : isInferred ? 1.8 : 2.1,
          strokeDasharray: isInferred ? '6 4' : undefined,
          opacity: hasFocus && !isHighlighted ? 0.16 : 0.96,
          cursor: 'pointer',
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          width: 16,
          height: 16,
          color: edgeColor,
        },
      }
    })

    return {
      canvasNodes: flowNodes,
      canvasEdges: flowEdges,
      standaloneIamNodes: iamRawNodes.sort((a, b) => displayResourceName(a).localeCompare(displayResourceName(b))),
    }
  }, [
    topology,
    allNodes,
    allEdges,
    highlightedBlastRadius,
    spofBadgeLabel,
    spofBadgeTooltip,
    searchQuery,
    categoryFilter,
    typeFilter,
    showInferred,
    showStandaloneIam,
    globalStandaloneRoleIds,
    selectedNodeId,
    selectedEdgeId,
    selectedHighlightSet,
    dragOverrides,
  ])

  // Auto-expand IAM section if user explicitly filters for IAM role
  useEffect(() => {
    if (typeFilter === 'aws_iam_role' && iamCollapsed) {
      setIamCollapsed(false)
    }
  }, [typeFilter, iamCollapsed])

  // Readable Fit-to-Screen zoom calculation (never shrinks nodes into unreadable specks)
  const fitReadableView = useCallback(
    (duration = 220) => {
      if (!rfInstance || canvasNodes.length === 0) return
      const el = canvasWrapRef.current
      const cw = el?.clientWidth || 840
      const ch = el?.clientHeight || 620

      let minX = Infinity
      let minY = Infinity
      let maxX = -Infinity
      let maxY = -Infinity

      const hasLeftBus = canvasEdges.some((e) => (e.data as ArchitectureEdgeData | undefined)?.sideEntry === 'left')
      const hasRightBus = canvasEdges.some((e) => (e.data as ArchitectureEdgeData | undefined)?.sideEntry === 'right')
      const leftPad = hasLeftBus ? 72 : 24
      const rightPad = hasRightBus ? 56 : 24

      for (const n of canvasNodes) {
        minX = Math.min(minX, n.position.x - leftPad)
        minY = Math.min(minY, n.position.y - 18)
        maxX = Math.max(maxX, n.position.x + CARD_WIDTH + rightPad)
        maxY = Math.max(maxY, n.position.y + CARD_HEIGHT_EST + 20)
      }

      const boundsW = Math.max(300, maxX - minX)
      const boundsH = Math.max(220, maxY - minY)

      const padX = 36
      const padY = 48
      const fitZoom = Math.min((cw - padX) / boundsW, (ch - padY) / boundsH)
      const minReadableZoom = cw < 640 ? 0.5 : 0.66
      const targetZoom = Number(Math.min(1.06, Math.max(minReadableZoom, fitZoom)).toFixed(2))

      const centerX = minX + boundsW / 2
      const topBiasY = fitZoom >= minReadableZoom ? minY + boundsH / 2 : minY + (ch / targetZoom) * 0.44

      const vx = cw / 2 - centerX * targetZoom
      const vy = ch / 2 - topBiasY * targetZoom + 10

      rfInstance.setViewport({ x: vx, y: vy, zoom: targetZoom }, { duration })
      setCurrentZoom(targetZoom)
    },
    [rfInstance, canvasNodes, canvasEdges]
  )

  const handleResetLayout = useCallback(() => {
    setDragOverrides({})
    setSearchQuery('')
    setCategoryFilter('all')
    setTypeFilter('all')
    setShowInferred(true)
    setShowStandaloneIam(true)
    setSelectedNodeId(null)
    setSelectedEdgeId(null)
    onNodeSelect?.(null)
    setLayoutVersion((v) => v + 1)
  }, [onNodeSelect])

  useEffect(() => {
    const timer = setTimeout(() => {
      fitReadableView(200)
    }, 65)
    return () => clearTimeout(timer)
  }, [fitReadableView, iamCollapsed, isFullscreen, layoutVersion, inspectorSelectedKey(selectedNodeId, selectedEdgeId)])

  useEffect(() => {
    if (!isFullscreen) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setIsFullscreen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [isFullscreen])

  if (!topology || allNodes.length === 0) {
    return (
      <div className="atlas-card p-12 text-center text-gray-500">
        <Network className="w-8 h-8 mx-auto mb-2 text-gray-600" />
        <p className="text-xs">No graph topology data available for this view.</p>
      </div>
    )
  }

  const standaloneCount = globalStandaloneRoleIds.size
  const visibleTotalCount = canvasNodes.length + standaloneIamNodes.length
  const hasIamSideSection = showStandaloneIam && standaloneIamNodes.length > 0 && canvasNodes.length > 0
  const onlyIamVisible = canvasNodes.length === 0 && standaloneIamNodes.length > 0

  return (
    <div
      className={cn(
        'space-y-3',
        isFullscreen
          ? 'fixed inset-3 z-50 bg-gray-950 border border-gray-800 rounded-2xl p-4 shadow-2xl flex flex-col'
          : ''
      )}
      data-testid="dependency-graph-container"
    >
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2 flex-wrap">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-gray-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search name, type, ID..."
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

          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="bg-gray-900 border border-gray-800 rounded-lg px-2.5 py-1.5 text-xs text-gray-200 focus:outline-none focus:border-indigo-500"
            data-testid="graph-type-filter"
          >
            <option value="all">All Resource Types ({allNodes.length})</option>
            {resourceTypes.map(([t, cnt]) => (
              <option key={t} value={t}>
                {t} ({cnt})
              </option>
            ))}
          </select>

          <label className="flex items-center gap-1.5 text-[11px] text-gray-300 cursor-pointer px-2.5 py-1.5 rounded-lg bg-gray-900 border border-gray-800">
            <input
              type="checkbox"
              checked={showInferred}
              onChange={(e) => setShowInferred(e.target.checked)}
              className="rounded border-gray-700 bg-gray-950 text-purple-500 focus:ring-0"
            />
            <span>Show Inferred Edges</span>
          </label>

          {standaloneCount > 0 && (
            <button
              type="button"
              onClick={() => setShowStandaloneIam((v) => !v)}
              className={cn(
                'flex items-center gap-1.5 text-[11px] px-2.5 py-1.5 rounded-lg border transition-colors',
                showStandaloneIam
                  ? 'bg-amber-500/10 text-amber-200 border-amber-500/30'
                  : 'bg-gray-900 text-gray-400 border-gray-800 hover:text-gray-200'
              )}
              data-testid="toggle-standalone-iam"
            >
              {showStandaloneIam ? <Eye className="w-3.5 h-3.5" /> : <EyeOff className="w-3.5 h-3.5" />}
              <span>Standalone IAM ({standaloneCount})</span>
            </button>
          )}
        </div>

        {/* Zoom / Fit / Reset / Fullscreen Controls */}
        <div className="flex items-center gap-1.5 flex-wrap">
          <span className="text-[11px] font-mono text-gray-400 px-2 py-1 rounded bg-gray-900/80 border border-gray-800 hidden sm:inline">
            {Math.round(currentZoom * 100)}%
          </span>
          <button
            type="button"
            onClick={() => rfInstance?.zoomIn({ duration: 180 })}
            className="p-1.5 rounded-lg bg-gray-900 border border-gray-800 text-gray-300 hover:text-white hover:border-gray-700"
            title="Zoom in"
            aria-label="Zoom in"
            data-testid="btn-zoom-in"
          >
            <ZoomIn className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={() => rfInstance?.zoomOut({ duration: 180 })}
            className="p-1.5 rounded-lg bg-gray-900 border border-gray-800 text-gray-300 hover:text-white hover:border-gray-700"
            title="Zoom out"
            aria-label="Zoom out"
            data-testid="btn-zoom-out"
          >
            <ZoomOut className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={() => fitReadableView(250)}
            className="px-2.5 py-1.5 rounded-lg bg-gray-900 border border-gray-800 text-[11px] text-gray-200 hover:text-white hover:border-gray-700 flex items-center gap-1"
            title="Fit architecture to a readable zoom level"
            data-testid="btn-fit-view"
          >
            <Scan className="w-3.5 h-3.5 text-indigo-400" />
            <span>Fit to Screen</span>
          </button>
          <button
            type="button"
            onClick={handleResetLayout}
            className="px-2.5 py-1.5 rounded-lg bg-gray-900 border border-gray-800 text-[11px] text-gray-200 hover:text-white hover:border-gray-700 flex items-center gap-1"
            title="Reset layout and filters"
            data-testid="btn-reset-layout"
          >
            <RotateCcw className="w-3.5 h-3.5 text-emerald-400" />
            <span>Reset</span>
          </button>
          <button
            type="button"
            onClick={() => setIsFullscreen((v) => !v)}
            className="px-2.5 py-1.5 rounded-lg bg-gray-900 border border-gray-800 text-[11px] text-gray-200 hover:text-white hover:border-gray-700 flex items-center gap-1"
            title={isFullscreen ? 'Exit fullscreen (Esc)' : 'Fullscreen topology view'}
            data-testid="btn-fullscreen-graph"
          >
            {isFullscreen ? (
              <Minimize2 className="w-3.5 h-3.5 text-amber-400" />
            ) : (
              <Maximize2 className="w-3.5 h-3.5 text-indigo-400" />
            )}
            <span>{isFullscreen ? 'Exit' : 'Fullscreen'}</span>
          </button>
        </div>
      </div>

      {/* Live Legend Strip */}
      <div
        className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-lg bg-gray-900/75 border border-gray-800 text-[11px]"
        data-testid="graph-legend"
      >
        <div className="flex flex-wrap items-center gap-3 text-gray-300">
          <span className="flex items-center gap-1.5">
            <span className="w-4 h-0.5 bg-blue-400 inline-block" /> Explicit ({edgeCounts.explicit})
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-4 h-0.5 border-t-2 border-dashed border-purple-400 inline-block" /> Inferred (
            {edgeCounts.inferred})
          </span>
          <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-gray-950 border border-gray-800 text-gray-300">
            Components: {topology.connected_components ?? 0}
          </span>
          {standaloneCount > 0 && (
            <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-gray-950 border border-gray-800 text-amber-300">
              Standalone IAM Roles: {standaloneCount}
            </span>
          )}
        </div>
        <span className="text-[11px] text-gray-400">
          Showing {visibleTotalCount} of {allNodes.length} resources · Click any resource or relationship line to inspect
        </span>
      </div>

      {/* Main Layout: Network Infrastructure Canvas + Collapsible Standalone IAM Resources + Node/Edge Inspector */}
      <div
        className={cn(
          'flex flex-col lg:flex-row gap-3 items-stretch',
          isFullscreen ? 'flex-1 min-h-0' : ''
        )}
      >
        {/* Network Infrastructure Diagram Canvas */}
        {!onlyIamVisible && (
          <div
            ref={canvasWrapRef}
            className={cn(
              'bg-gray-950 rounded-xl border border-gray-800 overflow-hidden relative flex-1 min-w-0',
              isFullscreen ? 'h-full min-h-[460px]' : 'h-[580px] lg:h-[660px]'
            )}
            data-testid="section-network-infra"
          >
            {/* Visual Section Label: Network Infrastructure */}
            <div className="absolute top-3 left-3 z-10 pointer-events-none flex flex-wrap items-center gap-2">
              <div className="px-3 py-1.5 rounded-lg bg-slate-900/90 border border-emerald-500/40 backdrop-blur-sm shadow-md flex items-center gap-2">
                <Network className="w-3.5 h-3.5 text-emerald-400" />
                <span className="text-xs font-bold tracking-wide text-white uppercase">Network Infrastructure</span>
                <span className="text-[11px] font-mono text-emerald-300 px-1.5 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/30">
                  {canvasNodes.length} resources · {canvasEdges.length} edges
                </span>
              </div>
            </div>

            <ReactFlow
              nodes={canvasNodes}
              edges={canvasEdges}
              nodeTypes={NODE_TYPES}
              edgeTypes={EDGE_TYPES}
              minZoom={0.25}
              maxZoom={2}
              nodesConnectable={false}
              onInit={(inst) => setRfInstance(inst)}
              onMoveEnd={(_, vp) => setCurrentZoom(vp.zoom)}
              onNodeDragStop={(_, node) => {
                setDragOverrides((prev) => ({ ...prev, [node.id]: node.position }))
              }}
              onNodeClick={(_, n) => {
                const found = allNodes.find((tn) => tn.id === n.id) || null
                const nextId = n.id === selectedNodeId ? null : n.id
                setSelectedEdgeId(null)
                setSelectedNodeId(nextId)
                onNodeSelect?.(nextId ? found : null)
              }}
              onEdgeClick={(_, edge) => {
                setSelectedNodeId(null)
                onNodeSelect?.(null)
                setSelectedEdgeId(edge.id === selectedEdgeId ? null : edge.id)
              }}
              onPaneClick={() => {
                setSelectedNodeId(null)
                setSelectedEdgeId(null)
                onNodeSelect?.(null)
              }}
            >
              <Background color="#1e293b" gap={24} size={1} />
              <Controls
                showInteractive={false}
                position="bottom-left"
                className="!bg-slate-900/95 !border !border-slate-700/80 !rounded-lg !shadow-lg [&>button]:!bg-slate-900 [&>button]:!border-b-slate-800 [&>button]:!fill-slate-200 hover:[&>button]:!bg-slate-800"
              />
              <MiniMap
                position="bottom-right"
                style={{ width: 118, height: 74, margin: 10 }}
                nodeColor={(n) =>
                  n.id === selectedNodeId
                    ? '#fbbf24'
                    : highlightedBlastRadius.includes(n.id)
                      ? '#ef4444'
                      : '#60a5fa'
                }
                maskColor="rgba(3, 7, 18, 0.78)"
                className="bg-gray-900/95 border border-gray-800 rounded-lg hidden md:block"
              />
            </ReactFlow>
          </div>
        )}

        {/* Collapsible Visual Section: Standalone IAM Resources */}
        {(hasIamSideSection || onlyIamVisible) && (
          <div
            className={cn(
              'bg-gray-950 rounded-xl border border-amber-500/30 flex flex-col overflow-hidden transition-all',
              onlyIamVisible
                ? 'flex-1 h-[580px] lg:h-[660px]'
                : iamCollapsed
                ? 'w-full lg:w-12 flex-shrink-0'
                : isFullscreen
                ? 'w-full lg:w-[292px] xl:w-[308px] h-full flex-shrink-0'
                : 'w-full lg:w-[292px] xl:w-[308px] h-[360px] lg:h-[660px] flex-shrink-0'
            )}
            data-testid="standalone-iam-section"
          >
            {/* Section Header */}
            <div
              className={cn(
                'px-3 py-2.5 bg-slate-900/90 border-b border-gray-800 flex items-center justify-between gap-2',
                iamCollapsed && !onlyIamVisible ? 'lg:flex-col lg:py-3 lg:px-1.5 lg:h-full lg:border-b-0' : ''
              )}
            >
              {(!iamCollapsed || onlyIamVisible) ? (
                <>
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <KeyRound className="w-3.5 h-3.5 text-amber-400 flex-shrink-0" />
                      <h3 className="text-[11px] font-bold uppercase tracking-wide text-white leading-tight">
                        Standalone IAM Resources
                      </h3>
                      <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/35 flex-shrink-0">
                        {standaloneIamNodes.length}
                      </span>
                    </div>
                    <p className="text-[11px] text-gray-400 mt-0.5">
                      Unattached IAM roles (not connected to VPC resources)
                    </p>
                  </div>
                  {!onlyIamVisible && (
                    <button
                      type="button"
                      onClick={() => setIamCollapsed(true)}
                      className="p-1.5 rounded-lg bg-gray-800/80 hover:bg-gray-800 text-gray-300 hover:text-white flex-shrink-0"
                      title="Collapse Standalone IAM section"
                      aria-label="Collapse Standalone IAM section"
                      data-testid="toggle-iam-collapse"
                    >
                      <ChevronRight className="w-4 h-4" />
                    </button>
                  )}
                </>
              ) : (
                <button
                  type="button"
                  onClick={() => setIamCollapsed(false)}
                  className="flex items-center lg:flex-col gap-2 w-full justify-between lg:justify-start py-1 text-amber-300 hover:text-amber-200"
                  title="Expand Standalone IAM Resources"
                  aria-label="Expand Standalone IAM Resources"
                  data-testid="toggle-iam-collapse"
                >
                  <ChevronLeft className="w-4 h-4" />
                  <KeyRound className="w-4 h-4" />
                  <span className="text-[11px] font-mono font-bold bg-amber-500/15 px-1.5 py-0.5 rounded border border-amber-500/30">
                    {standaloneIamNodes.length}
                  </span>
                  <span className="text-[11px] font-semibold lg:[writing-mode:vertical-rl] lg:rotate-180 tracking-wide">
                    Standalone IAM Resources
                  </span>
                </button>
              )}
            </div>

            {/* Readable IAM Card List */}
            {(!iamCollapsed || onlyIamVisible) && (
              <div
                className={cn(
                  'p-3 overflow-y-auto flex-1',
                  onlyIamVisible ? 'grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5 content-start' : 'space-y-2'
                )}
              >
                {standaloneIamNodes.map((roleNode) => {
                  const isRoleSelected = roleNode.id === selectedNodeId
                  const roleName = displayResourceName(roleNode)
                  return (
                    <button
                      type="button"
                      key={roleNode.id}
                      onClick={() => {
                        const nextId = isRoleSelected ? null : roleNode.id
                        setSelectedEdgeId(null)
                        setSelectedNodeId(nextId)
                        onNodeSelect?.(nextId ? roleNode : null)
                      }}
                      data-testid={`graph-node-${roleNode.id}`}
                      title={roleNode.id}
                      className={cn(
                        'w-full text-left rounded-xl border p-3 transition-all bg-slate-900/95 hover:bg-slate-900 relative overflow-hidden',
                        isRoleSelected
                          ? 'border-amber-400 ring-2 ring-amber-400/50'
                          : 'border-amber-500/35 hover:border-amber-400/70'
                      )}
                    >
                      <div className="absolute inset-y-0 left-0 w-1 bg-amber-400" />
                      <div className="pl-2 space-y-1.5">
                        <div className="flex items-start justify-between gap-2">
                          <span className="text-[13px] font-semibold text-white leading-snug break-words">
                            {formatWordWrappedName(roleName)}
                          </span>
                          <KeyRound className="w-3.5 h-3.5 text-amber-400 flex-shrink-0 mt-0.5" />
                        </div>
                        {roleNode.resource_id && roleNode.resource_id !== roleName && (
                          <div className="text-xs font-mono text-gray-400 truncate">{roleNode.resource_id}</div>
                        )}
                        <div className="flex items-center justify-between gap-2 pt-0.5">
                          <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-gray-800 text-gray-200 border border-gray-700">
                            {roleNode.type}
                          </span>
                          <span className="text-[10px] font-semibold uppercase text-amber-300 bg-amber-500/10 px-1.5 py-0.5 rounded border border-amber-500/25">
                            Standalone IAM
                          </span>
                        </div>
                      </div>
                    </button>
                  )
                })}
              </div>
            )}
          </div>
        )}

        {/* Selected Node Inspector */}
        {selectedNode && (
          <div
            className={cn(
              'atlas-card p-4 space-y-3 overflow-y-auto w-full lg:w-80 xl:w-[350px] flex-shrink-0',
              isFullscreen ? 'h-full' : 'lg:h-[660px]'
            )}
            data-testid="graph-node-inspector"
          >
            <div className="flex items-start justify-between gap-2 pb-2 border-b border-gray-800">
              <div className="min-w-0">
                <span className="text-[10px] font-mono uppercase text-indigo-400 block">Selected Resource</span>
                <h4 className="text-sm font-bold text-white break-all">{displayResourceName(selectedNode)}</h4>
                <span className="text-[11px] font-mono text-gray-400 break-all block mt-0.5">{selectedNode.id}</span>
                {selectedNode.resource_id && selectedNode.resource_id !== displayResourceName(selectedNode) && (
                  <span className="text-[11px] font-mono text-gray-500 break-all block">
                    ID: {selectedNode.resource_id}
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={() => {
                  setSelectedNodeId(null)
                  onNodeSelect?.(null)
                }}
                className="p-1 rounded hover:bg-gray-800 text-gray-500"
                aria-label="Close inspector"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="p-2 rounded bg-gray-900/70 border border-gray-800">
                <span className="text-[10px] text-gray-500 block">Type</span>
                <span className="font-mono text-[11px] text-gray-200 break-all">{selectedNode.type}</span>
              </div>
              <div className="p-2 rounded bg-gray-900/70 border border-gray-800">
                <span className="text-[10px] text-gray-500 block">Category / Action</span>
                <span className="font-mono text-[11px] uppercase text-white">
                  {selectedNode.category} · {selectedNode.action}
                </span>
              </div>
            </div>

            <div className="p-2.5 rounded bg-indigo-500/5 border border-indigo-500/20 text-xs space-y-1">
              <span className="text-[11px] font-semibold text-indigo-300 flex items-center gap-1">
                <Info className="w-3.5 h-3.5" /> Topology Explanation
              </span>
              <p className="text-xs text-gray-300 leading-relaxed">
                {selectedNode.criticality_reason ||
                  (selectedNode.is_spof
                    ? 'Graph articulation point connecting independent infrastructure branches (not a confirmed production SPOF).'
                    : selectedNode.is_critical
                      ? 'Core infrastructure resource.'
                      : 'Workload or IAM resource in the topology.')}
              </p>
            </div>

            <div>
              <span className="text-xs font-semibold text-sky-300 flex items-center gap-1 mb-1.5">
                <ArrowUpRight className="w-3.5 h-3.5 text-sky-400" />
                Depends On (Upstream: {selectedNode.upstream?.length ?? 0})
              </span>
              {selectedNode.upstream && selectedNode.upstream.length > 0 ? (
                <div className="flex flex-wrap gap-1.5">
                  {selectedNode.upstream.map((u) => (
                    <button
                      type="button"
                      key={u}
                      onClick={() => setSelectedNodeId(u)}
                      className="text-[11px] font-mono px-2 py-1 rounded bg-sky-950/40 border border-sky-800/50 text-sky-300 hover:border-sky-400 text-left break-all"
                    >
                      {u}
                    </button>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-gray-600">No upstream dependencies</p>
              )}
            </div>

            <div>
              <span className="text-xs font-semibold text-orange-300 flex items-center gap-1 mb-1.5">
                <ArrowDownLeft className="w-3.5 h-3.5 text-orange-400" />
                Impacted If Changed (Downstream: {selectedNode.downstream?.length ?? 0})
              </span>
              {selectedNode.downstream && selectedNode.downstream.length > 0 ? (
                <div className="flex flex-wrap gap-1.5">
                  {selectedNode.downstream.map((d) => (
                    <button
                      type="button"
                      key={d}
                      onClick={() => setSelectedNodeId(d)}
                      className="text-[11px] font-mono px-2 py-1 rounded bg-orange-950/30 border border-orange-800/40 text-orange-300 hover:border-orange-400 text-left break-all"
                    >
                      {d}
                    </button>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-gray-600">No downstream dependents (leaf node)</p>
              )}
            </div>
          </div>
        )}

        {/* Selected Edge Inspector */}
        {!selectedNode && selectedEdge && (
          <div
            className={cn(
              'atlas-card p-4 space-y-3 overflow-y-auto w-full lg:w-80 xl:w-[350px] flex-shrink-0',
              isFullscreen ? 'h-full' : 'lg:h-[660px]'
            )}
            data-testid="graph-edge-inspector"
          >
            <div className="flex items-start justify-between gap-2 pb-2 border-b border-gray-800">
              <div>
                <span className="text-[10px] font-mono uppercase text-amber-400 block">Selected Relationship</span>
                <h4 className="text-sm font-semibold text-white mt-0.5">
                  {selectedEdge.is_inferred ? 'Inferred Architectural Dependency' : 'Verified Explicit AWS Reference'}
                </h4>
              </div>
              <button
                type="button"
                onClick={() => setSelectedEdgeId(null)}
                className="p-1 rounded hover:bg-gray-800 text-gray-500"
                aria-label="Close relationship inspector"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-2.5 text-xs">
              <div className="p-2.5 rounded bg-gray-900/70 border border-gray-800 space-y-1">
                <span className="text-[10px] text-gray-500 block">Dependency Direction</span>
                <div className="font-mono text-[11px] text-indigo-300 break-all">{selectedEdge.source}</div>
                <div className="flex items-center gap-1 text-[11px] text-gray-400">
                  <ArrowRight className="w-3.5 h-3.5 text-amber-400" /> depends on
                </div>
                <div className="font-mono text-[11px] text-emerald-300 break-all">{selectedEdge.target}</div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div className="p-2 rounded bg-gray-900/70 border border-gray-800">
                  <span className="text-[10px] text-gray-500 block">Evidence Type</span>
                  <span className={cn('font-mono text-xs', selectedEdge.is_inferred ? 'text-purple-300' : 'text-blue-300')}>
                    {selectedEdge.is_inferred ? 'INFERRED' : 'EXPLICIT'}
                  </span>
                </div>
                <div className="p-2 rounded bg-gray-900/70 border border-gray-800">
                  <span className="text-[10px] text-gray-500 block">Attribute / Rule</span>
                  <span className="font-mono text-xs text-gray-200 break-all">
                    {selectedEdge.source_field || selectedEdge.label || selectedEdge.relationship}
                  </span>
                </div>
              </div>

              {selectedEdge.reason && (
                <div className="p-2.5 rounded bg-indigo-500/5 border border-indigo-500/20 space-y-1">
                  <span className="text-[11px] font-semibold text-indigo-300">Supporting Evidence</span>
                  <p className="text-xs text-gray-300 leading-relaxed">{selectedEdge.reason}</p>
                </div>
              )}

              <div className="flex gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => {
                    setSelectedEdgeId(null)
                    setSelectedNodeId(selectedEdge.source)
                  }}
                  className="btn-secondary text-xs flex-1 justify-center"
                >
                  Inspect Source
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedEdgeId(null)
                    setSelectedNodeId(selectedEdge.target)
                  }}
                  className="btn-secondary text-xs flex-1 justify-center"
                >
                  Inspect Target
                </button>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Empty state if active filters match nothing */}
      {visibleTotalCount === 0 && (
        <div className="atlas-card p-6 text-center text-xs text-gray-400">
          No resources match the current search/filter criteria.{' '}
          <button type="button" onClick={handleResetLayout} className="text-indigo-400 underline ml-1">
            Reset filters
          </button>
        </div>
      )}

      {/* Edge direction note */}
      <p className="text-[11px] text-gray-500">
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

function inspectorSelectedKey(nodeId: string | null, edgeId: string | null): string {
  return `${nodeId ? 'N' : ''}${edgeId ? 'E' : ''}`
}

export function DependencyGraphView(props: DependencyGraphViewProps) {
  return (
    <ReactFlowProvider>
      <DependencyGraphInner {...props} />
    </ReactFlowProvider>
  )
}
