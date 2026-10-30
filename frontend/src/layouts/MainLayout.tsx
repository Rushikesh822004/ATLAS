import { Outlet, NavLink, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard, Server, GitBranch, Zap, ShieldCheck,
  FileText, Settings, LogOut, Activity, AlertTriangle,
  Database, ChevronRight, User
} from 'lucide-react'
import { useAuthStore } from '@/app/store'
import { cn } from '@/utils'

const navItems = [
  { to: '/dashboard', icon: LayoutDashboard, label: 'Overview' },
  { to: '/infrastructure', icon: Server, label: 'Infrastructure' },
  { to: '/changes', icon: GitBranch, label: 'Change Intelligence' },
  { to: '/chaos', icon: Zap, label: 'Chaos Laboratory' },
  { to: '/security', icon: ShieldCheck, label: 'Security' },
  { to: '/resilience', icon: AlertTriangle, label: 'Resilience Debt' },
  { to: '/passports', icon: FileText, label: 'Passports' },
  { to: '/settings', icon: Settings, label: 'Settings' },
]

export function MainLayout() {
  const { user, logout } = useAuthStore()
  const navigate = useNavigate()

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  return (
    <div className="flex h-screen bg-gray-950 overflow-hidden">
      {/* ── Sidebar ──────────────────────────────────────────────────────── */}
      <aside className="w-60 flex-shrink-0 bg-gray-900 border-r border-gray-800 flex flex-col">
        {/* Logo */}
        <div className="h-16 flex items-center px-5 border-b border-gray-800">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg gradient-atlas flex items-center justify-center">
              <Activity className="w-4 h-4 text-white" strokeWidth={2.5} />
            </div>
            <div>
              <div className="text-sm font-bold text-white tracking-wide">ATLAS</div>
              <div className="text-[10px] text-gray-500 leading-tight">Cloud Intelligence</div>
            </div>
          </div>
        </div>

        {/* Navigation */}
        <nav className="flex-1 px-3 py-4 space-y-0.5 overflow-y-auto">
          <p className="section-heading px-2 mb-3">Platform</p>
          {navItems.map(({ to, icon: Icon, label }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 px-3 py-2 rounded-lg text-sm transition-colors group',
                  isActive
                    ? 'bg-indigo-600/15 text-indigo-300 font-medium'
                    : 'text-gray-400 hover:text-gray-200 hover:bg-gray-800'
                )
              }
            >
              {({ isActive }) => (
                <>
                  <Icon
                    className={cn('w-4 h-4 flex-shrink-0', isActive ? 'text-indigo-400' : 'text-gray-500 group-hover:text-gray-300')}
                  />
                  <span className="flex-1">{label}</span>
                  {isActive && <ChevronRight className="w-3 h-3 text-indigo-500" />}
                </>
              )}
            </NavLink>
          ))}
        </nav>

        {/* User footer */}
        <div className="p-3 border-t border-gray-800">
          <div className="flex items-center gap-3 p-2 rounded-lg hover:bg-gray-800 transition-colors cursor-pointer">
            <div className="w-7 h-7 rounded-full bg-indigo-600/30 flex items-center justify-center flex-shrink-0">
              <User className="w-3.5 h-3.5 text-indigo-400" />
            </div>
            <div className="flex-1 min-w-0">
              <div className="text-xs font-medium text-gray-200 truncate">{user?.full_name || 'User'}</div>
              <div className="text-[10px] text-gray-500 capitalize">{user?.role || 'viewer'}</div>
            </div>
            <button
              onClick={handleLogout}
              className="p-1 rounded hover:bg-gray-700 text-gray-500 hover:text-red-400 transition-colors"
              title="Sign out"
            >
              <LogOut className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </aside>

      {/* ── Main Content ─────────────────────────────────────────────────── */}
      <main className="flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  )
}

