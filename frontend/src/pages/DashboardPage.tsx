import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import {
  Server, GitBranch, Zap, ShieldAlert,
  TrendingUp, Clock, AlertTriangle, CheckCircle2,
  Activity, ArrowUpRight, RefreshCw, Compass, Plus
} from 'lucide-react'
import { awsApi, dashboardApi } from '@/services/api'
import { useAuthStore } from '@/app/store'
import { cn, timeAgo, changeStatusConfig } from '@/utils'
import {
  ResponsiveContainer, PieChart, Pie, Cell, Tooltip
} from 'recharts'

function StatCard({
  label, value, icon: Icon, trend, color = 'indigo', description
}: {
  label: string
  value: number | string
  icon: React.ElementType
  trend?: string
  color?: 'indigo' | 'emerald' | 'red' | 'amber' | 'blue'
  description?: string
}) {
  const colorMap = {
    indigo: 'text-indigo-400 bg-indigo-500/10',
    emerald: 'text-emerald-400 bg-emerald-500/10',
    red: 'text-red-400 bg-red-500/10',
    amber: 'text-amber-400 bg-amber-500/10',
    blue: 'text-blue-400 bg-blue-500/10',
  }

  return (
    <div className="atlas-card p-5">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs text-gray-500 font-medium">{label}</p>
          <p className="text-2xl font-bold text-white mt-1">{value.toLocaleString()}</p>
          {description && <p className="text-xs text-gray-600 mt-0.5">{description}</p>}
        </div>
        <div className={cn('w-9 h-9 rounded-lg flex items-center justify-center', colorMap[color])}>
          <Icon className="w-4.5 h-4.5" />
        </div>
      </div>
      {trend && (
        <div className="mt-3 flex items-center gap-1 text-xs text-gray-500">
          <ArrowUpRight className="w-3 h-3 text-emerald-500" />
          {trend}
        </div>
      )}
    </div>
  )
}

const RISK_COLORS: Record<string, string> = {
  critical: '#ef4444',
  high: '#f97316',
  medium: '#eab308',
  low: '#3b82f6',
  info: '#6b7280',
}

export function DashboardPage() {
  const navigate = useNavigate()
  const { user } = useAuthStore()
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['dashboard-stats'],
    queryFn: () => dashboardApi.getStats(false),
    refetchInterval: 60_000,
  })
  const { data: awsConnData } = useQuery({
    queryKey: ['aws-connections-dashboard'],
    queryFn: awsApi.connections,
    retry: false,
  })

  const riskChartData = data
    ? Object.entries(data.risk_distribution).map(([level, count]) => ({
        name: level.charAt(0).toUpperCase() + level.slice(1),
        value: count,
        color: RISK_COLORS[level] || '#6b7280',
      }))
    : []

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold text-white">Platform Overview</h1>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              LIVE DATABASE METRICS
            </span>
            <span
              data-testid="dashboard-user-role"
              className={cn(
                'text-[10px] font-mono uppercase px-2 py-0.5 rounded border font-semibold',
                user?.role === 'admin'
                  ? 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30'
                  : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
              )}
            >
              ROLE: {user?.role || 'viewer'}
            </span>
            <button
              type="button"
              onClick={() => navigate('/infrastructure')}
              className={cn(
                'text-[10px] font-mono px-2 py-0.5 rounded border transition-colors',
                awsConnData?.overall_status === 'CONNECTED'
                  ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20 hover:bg-emerald-500/20'
                  : 'bg-gray-800 text-gray-400 border-gray-700 hover:text-gray-200'
              )}
              data-testid="dashboard-aws-status"
            >
              {awsConnData?.overall_status === 'CONNECTED' ? 'LIVE AWS CONNECTED' : 'AWS: NOT CONNECTED'}
            </button>
          </div>
          <p className="text-sm text-gray-500 mt-0.5">All counters below are queried directly from persisted tenant records.</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => navigate('/welcome')}
            className="btn-primary text-xs flex items-center gap-1.5"
            data-testid="btn-dashboard-guided-tour"
          >
            <Compass className="w-3.5 h-3.5" />
            Guided Demo
          </button>
          <button
            onClick={() => navigate('/changes')}
            className="btn-secondary text-xs flex items-center gap-1.5"
          >
            <Plus className="w-3.5 h-3.5" />
            Submit Plan
          </button>
          <button
            onClick={() => refetch()}
            className="btn-secondary text-xs"
            disabled={isLoading}
          >
            <RefreshCw className={cn('w-3.5 h-3.5', isLoading && 'animate-spin')} />
            Refresh
          </button>
        </div>
      </div>

      {/* Quick Beginner Orientation Card */}
      <div className="p-4 rounded-xl bg-indigo-500/5 border border-indigo-500/20 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="space-y-0.5">
          <p className="text-xs font-semibold text-indigo-300">
            New to ATLAS or Cloud Resilience?
          </p>
          <p className="text-xs text-gray-400">
            Follow our 9-step beginner tour with 5 ready-to-run Terraform scenarios — no AWS credentials required.
          </p>
        </div>
        <button
          type="button"
          onClick={() => navigate('/welcome')}
          className="text-xs font-medium text-indigo-300 hover:text-white px-3 py-1.5 rounded-lg bg-indigo-500/15 border border-indigo-500/30 whitespace-nowrap"
        >
          Open Beginner Tour →
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-red-400 text-sm flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 flex-shrink-0" />
          Failed to load dashboard data. Verify the backend is running.
        </div>
      )}

      {isLoading && !data ? (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[...Array(8)].map((_, i) => (
            <div key={i} className="atlas-card p-5">
              <div className="skeleton h-3 w-24 mb-3 rounded" />
              <div className="skeleton h-7 w-16 rounded" />
            </div>
          ))}
        </div>
      ) : (
        <>
          {/* Stat Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              label="Total Resources"
              value={data?.total_resources ?? 0}
              icon={Server}
              color="indigo"
              description="Persisted snapshot resources"
            />
            <StatCard
              label="Healthy Resources"
              value={data?.healthy_resources ?? 0}
              icon={CheckCircle2}
              color="emerald"
            />
            <StatCard
              label="Critical Resources"
              value={data?.critical_resources ?? 0}
              icon={AlertTriangle}
              color="red"
            />
            <StatCard
              label="Total Changes"
              value={data?.total_changes ?? 0}
              icon={GitBranch}
              color="blue"
              description="Active assessed plans"
            />
            <StatCard
              label="Active Experiments"
              value={data?.active_experiments ?? 0}
              icon={Zap}
              color="amber"
            />
            <StatCard
              label="Resilience Debt"
              value={data?.open_resilience_debt ?? 0}
              icon={TrendingUp}
              color="red"
              description="Open issues"
            />
            <StatCard
              label="Security Findings"
              value={data?.security_findings ?? 0}
              icon={ShieldAlert}
              color="red"
              description="Unresolved"
            />
            <StatCard
              label="Pending Review"
              value={data?.pending_changes ?? 0}
              icon={Clock}
              color="amber"
              description="Awaiting approval"
            />
          </div>

          {/* Charts & Tables Row */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {/* Risk Distribution */}
            <div className="atlas-card p-5">
              <h3 className="text-sm font-semibold text-gray-200 mb-4">Risk Distribution</h3>
              {riskChartData.length === 0 ? (
                <div className="flex flex-col items-center justify-center h-36 text-gray-500 text-center">
                  <Activity className="w-6 h-6 mb-2 text-gray-600" />
                  <p className="text-xs">No assessments yet</p>
                  <button
                    type="button"
                    onClick={() => navigate('/welcome')}
                    className="text-xs text-indigo-400 hover:underline mt-1"
                  >
                    Try a sample scenario →
                  </button>
                </div>
              ) : (
                <ResponsiveContainer width="100%" height={160}>
                  <PieChart>
                    <Pie
                      data={riskChartData}
                      cx="50%"
                      cy="50%"
                      innerRadius={45}
                      outerRadius={70}
                      paddingAngle={2}
                      dataKey="value"
                    >
                      {riskChartData.map((entry, i) => (
                        <Cell key={i} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{ background: '#111827', border: '1px solid #374151', borderRadius: '8px' }}
                      labelStyle={{ color: '#9ca3af' }}
                      itemStyle={{ color: '#f9fafb' }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              )}
              {riskChartData.length > 0 && (
                <div className="grid grid-cols-2 gap-1 mt-2">
                  {riskChartData.map((entry) => (
                    <div key={entry.name} className="flex items-center gap-1.5">
                      <div className="w-2 h-2 rounded-full flex-shrink-0" style={{ background: entry.color }} />
                      <span className="text-xs text-gray-400">{entry.name}: {entry.value}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Recent Changes */}
            <div className="atlas-card p-5 lg:col-span-2">
              <h3 className="text-sm font-semibold text-gray-200 mb-4">Recent Changes</h3>
              {!data?.recent_changes?.length ? (
                <div className="flex flex-col items-center justify-center h-36 text-gray-500">
                  <GitBranch className="w-6 h-6 mb-2 text-gray-600" />
                  <p className="text-xs">No changes submitted yet</p>
                  <button
                    type="button"
                    onClick={() => navigate('/changes')}
                    className="btn-primary text-xs mt-3"
                  >
                    Submit Sample Terraform Plan
                  </button>
                </div>
              ) : (
                <div className="space-y-2">
                  {data.recent_changes.map((change) => {
                    const statusCfg = changeStatusConfig(change.status)
                    return (
                      <div
                        key={change.id}
                        onClick={() => navigate(`/changes/${change.id}`)}
                        className="flex items-center gap-3 p-2.5 rounded-lg hover:bg-gray-800/50 transition-colors cursor-pointer"
                      >
                        <GitBranch className="w-4 h-4 text-gray-600 flex-shrink-0" />
                        <div className="flex-1 min-w-0">
                          <p className="text-sm text-gray-200 truncate">{change.title}</p>
                          <p className="text-xs text-gray-600">{timeAgo(change.created_at)}</p>
                        </div>
                        <span className={cn(
                          'text-xs px-2 py-0.5 rounded-md font-medium',
                          statusCfg.color, statusCfg.bg
                        )}>
                          {statusCfg.label}
                        </span>
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  )
}
