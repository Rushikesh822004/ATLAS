import { Component, type ErrorInfo, type ReactNode } from 'react'
import { AlertTriangle, RefreshCw } from 'lucide-react'

interface ErrorBoundaryProps {
  children: ReactNode
  fallback?: ReactNode
  onReload?: () => void
}

interface ErrorBoundaryState {
  hasError: boolean
  error: Error | null
}

/**
 * Top-level React error boundary preventing unexpected rendering exceptions
 * from unmounting the entire application into a blank screen.
 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = {
    hasError: false,
    error: null,
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, error }
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('ATLAS UI ErrorBoundary caught an unexpected error:', error, errorInfo.componentStack)
  }

  handleReload = () => {
    if (this.props.onReload) {
      this.props.onReload()
      return
    }
    if (typeof window !== 'undefined' && window.location) {
      window.location.reload()
    }
  }

  handleReset = () => {
    this.setState({ hasError: false, error: null })
  }

  render() {
    if (this.state.hasError) {
      if (this.props.fallback) {
        return this.props.fallback
      }

      const safeMessage =
        typeof this.state.error?.message === 'string' && this.state.error.message.trim()
          ? this.state.error.message
          : 'An unexpected interface rendering error occurred.'

      return (
        <div
          className="min-h-screen bg-gray-950 text-gray-100 flex items-center justify-center p-6"
          data-testid="error-boundary-fallback"
          role="alert"
        >
          <div className="atlas-card max-w-md w-full p-6 space-y-4 border-red-500/30 bg-gray-900/90">
            <div className="flex items-start gap-3">
              <div className="p-2 rounded-lg bg-red-500/15 text-red-400 flex-shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div className="space-y-1">
                <h1 className="text-base font-semibold text-white">Something went wrong</h1>
                <p className="text-xs text-gray-400 leading-relaxed">
                  ATLAS encountered an unexpected rendering error. Reload the page to restore the interface. Your saved data is unaffected.
                </p>
              </div>
            </div>

            <div className="p-2.5 rounded bg-gray-950 border border-gray-800 text-[11px] font-mono text-red-300 break-words">
              {safeMessage}
            </div>

            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={this.handleReset}
                className="btn-secondary text-xs py-1.5 px-3"
                data-testid="btn-error-boundary-retry"
              >
                Try Again
              </button>
              <button
                type="button"
                onClick={this.handleReload}
                className="btn-primary text-xs py-1.5 px-3 flex items-center gap-1.5"
                data-testid="btn-error-boundary-reload"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Reload Page
              </button>
            </div>
          </div>
        </div>
      )
    }

    return this.props.children
  }
}
