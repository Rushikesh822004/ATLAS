import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { useEffect } from 'react'
import { useAuthStore } from '@/app/store'
import { ErrorBoundary } from '@/components/common/ErrorBoundary'
import { MainLayout } from '@/layouts/MainLayout'
import { LoginPage } from '@/pages/LoginPage'
import { WelcomePage } from '@/pages/WelcomePage'
import { DashboardPage } from '@/pages/DashboardPage'
import { InfrastructurePage } from '@/pages/InfrastructurePage'
import { ChangesPage } from '@/pages/ChangesPage'
import { ChangeDetailPage } from '@/pages/ChangeDetailPage'
import { ChaosPage } from '@/pages/ChaosPage'
import { PassportsPage } from '@/pages/PassportsPage'
import { GovernancePage } from '@/pages/GovernancePage'
import { SecurityPage } from '@/pages/SecurityPage'
import { ResiliencePage } from '@/pages/ResiliencePage'
import { SimulatorPage } from '@/pages/SimulatorPage'
import { CostPage } from '@/pages/CostPage'
import { SettingsPage } from '@/pages/SettingsPage'

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated)
  if (!isAuthenticated) return <Navigate to="/login" replace />
  return <>{children}</>
}

export default function App() {
  const loadUser = useAuthStore((s) => s.loadUser)

  useEffect(() => {
    loadUser()
  }, [loadUser])

  return (
    <BrowserRouter>
      <ErrorBoundary>
        <Routes>
          <Route path="/login" element={<LoginPage />} />

          <Route
            path="/"
            element={
              <ProtectedRoute>
                <MainLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="welcome" element={<WelcomePage />} />
            <Route path="dashboard" element={<DashboardPage />} />
            <Route path="infrastructure" element={<InfrastructurePage />} />
            <Route path="changes" element={<ChangesPage />} />
            <Route path="changes/:id" element={<ChangeDetailPage />} />
            <Route path="simulator" element={<SimulatorPage />} />
            <Route path="cost" element={<CostPage />} />
            <Route path="chaos" element={<ChaosPage />} />
            <Route path="security" element={<SecurityPage />} />
            <Route path="resilience" element={<ResiliencePage />} />
            <Route path="passports" element={<PassportsPage />} />
            <Route path="governance" element={<GovernancePage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>

          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </ErrorBoundary>
    </BrowserRouter>
  )
}
