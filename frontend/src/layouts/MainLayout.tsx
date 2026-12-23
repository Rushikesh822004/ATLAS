import { useState } from 'react'
import { Outlet, NavLink, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard, Server, GitBranch, Zap, ShieldCheck,
  FileText, Settings, LogOut, Activity, AlertTriangle,
  ChevronRight, User, Sliders, DollarSign, Compass, CheckSquare,
  Menu, X
} from 'lucide-react'
import { useAuthStore } from '@/app/store'
import { cn } from '@/utils'

const navItems: {
  to: string
  icon: typeof Compass
  label: string
  adminOnly?: boolean
}[] = [
  { to: '/welcome', icon: Compass, label: 'Guided Demo' },
  { to: '/dashboard', icon: LayoutDashboard, label: 'Overview' },
  { to: '/infrastructure', icon: Server, label: 'Infrastructure' },
  { to: '/changes', icon: GitBranch, label: 'Change Intelligence' },
  { to: '/simulator', icon: Sliders, label: 'Scenario Simulator' },
  { to: '/cost', icon: DollarSign, label: 'Cost Intelligence' },
  { to: '/chaos', icon: Zap, label: 'Chaos Laboratory' },
  { to: '/security', icon: ShieldCheck, label: 'Security' },
  { to: '/resilience', icon: AlertTriangle, label: 'Resilience Debt' },
  { to: '/passports', icon: FileText, label: 'Passports' },
  { to: '/governance', icon: CheckSquare, label: 'Governance' },
  { to: '/settings', icon: Settings, label: 'Admin & Settings', adminOnly: true },
]

export function getVisibleNavItems(role?: string | null) {
  const normalized = (role || 'viewer').toLowerCase()
  return navItems.filter((item) => !item.adminOnly || normalized === 'admin')
}

export function MainLayout() {
  const { user, logout } = useAuthStore()
  const navigate = useNavigate()
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const visibleNavItems = getVisibleNavItems(user?.role)

  const handleLogout = async () => {
    await logout()
    navigate('/login')
  }

  return (
    <div className="flex flex-col md:flex-row h-screen bg-gray-950 overflow-hidden">
      {/* Mobile Header */}
      <header className="md:hidden h-14 flex-shrink-0 bg-gray-900 border-b border-gray-800 px-4 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-7 h-7 rounded-lg gradient-atlas flex items-center justify-center">
            <Activity className="w-3.5 h-3.5 text-white" strokeWidth={2.5} />
          </div>
          <span className="text-sm font-bold text-white tracking-wide">ATLAS</span>
        </div>
        <button
          type="button"
          onClick={() => setMobileMenuOpen((v) => !v)}
          className="p-2 rounded-lg text-gray-300 hover:bg-gray-800"
          aria-label="Toggle navigation menu"
          data-testid="mobile-menu-toggle"
        >
          {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
        </button>
      </header>

      {/* Mobile Backdrop */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 bg-black/60 z-40 md:hidden"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-50 w-60 flex-shrink-0 bg-gray-900 border-r border-gray-800 flex flex-col transition-transform duration-200 md:static md:translate-x-0',
          mobileMenuOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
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

        <nav className="flex-1 px-3 py-4 space-y-0.5 overflow-y-auto">
          <p className="section-heading px-2 mb-3">Platform</p>
          {visibleNavItems.map(({ to, icon: Icon, label }) => (
            <NavLink
              key={to}
              to={to}
              onClick={() => setMobileMenuOpen(false)}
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

        <div className="p-3 border-t border-gray-800">
          <div className="flex items-center gap-3 p-2 rounded-lg hover:bg-gray-800 transition-colors cursor-pointer">
            <div className="w-7 h-7 rounded-full bg-indigo-600/30 flex items-center justify-center flex-shrink-0">
              <User className="w-3.5 h-3.5 text-indigo-400" />
            </div>
            <div className="flex-1 min-w-0">
              <div className="text-xs font-medium text-gray-200 truncate">{user?.full_name || 'User'}</div>
              <div className="mt-0.5 flex items-center gap-1.5">
                <span
                  data-testid="sidebar-user-role"
                  className={cn(
                    'text-[10px] font-mono uppercase px-1.5 py-0.5 rounded border',
                    user?.role === 'admin'
                      ? 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30'
                      : user?.role === 'engineer'
                      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                      : 'bg-gray-800 text-gray-400 border-gray-700'
                  )}
                >
                  {user?.role || 'viewer'}
                </span>
              </div>
            </div>
            <button
              onClick={handleLogout}
              className="p-1 rounded hover:bg-gray-700 text-gray-500 hover:text-red-400 transition-colors"
              title="Sign out"
              data-testid="btn-logout"
            >
              <LogOut className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 min-w-0 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  )
}
