import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  FileText,
  Download,
  CheckCircle,
  Shield,
  Hash,
  Loader2,
  AlertTriangle,
  XCircle,
  FileDown,
  ShieldAlert,
} from 'lucide-react'
import { passportsApi } from '@/services/api'
import { TermTooltip } from '@/components/common/TermTooltip'
import { ModuleGuide } from '@/components/common/ModuleGuide'
import { timeAgo, formatDate, cn } from '@/utils'
import type { ConsequencePassport, MinimalVerificationResponse, TamperVerificationResult } from '@/types'

interface VerificationState {
  isLoading: boolean
  result?: MinimalVerificationResponse
  error?: string
}

export function PassportsPage() {
  const [verificationMap, setVerificationMap] = useState<Record<string, VerificationState>>({})
  const [tamperMap, setTamperMap] = useState<Record<string, { loading: boolean; result?: TamperVerificationResult; error?: string }>>({})
  const [exportingId, setExportingId] = useState<string | null>(null)
  const [pdfExportingId, setPdfExportingId] = useState<string | null>(null)
  const [exportError, setExportError] = useState<string | null>(null)

  const { data: passports, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['passports'],
    queryFn: passportsApi.list,
    retry: false,
  })

  const handleVerify = async (passportId: string) => {
    setVerificationMap((prev) => ({
      ...prev,
      [passportId]: { isLoading: true },
    }))

    try {
      const res = await passportsApi.verify(passportId)
      setVerificationMap((prev) => ({
        ...prev,
        [passportId]: { isLoading: false, result: res },
      }))
    } catch (err: any) {
      const detail = err?.response?.data?.detail || err.message || 'Verification API request failed'
      setVerificationMap((prev) => ({
        ...prev,
        [passportId]: { isLoading: false, error: detail },
      }))
    }
  }

  const handleTamperDemo = async (passportId: string) => {
    setTamperMap((prev) => ({ ...prev, [passportId]: { loading: true } }))
    try {
      const res = await passportsApi.verifyTamper(passportId, 0)
      setTamperMap((prev) => ({ ...prev, [passportId]: { loading: false, result: res } }))
    } catch (err: any) {
      const detail = err?.response?.data?.detail || err.message || 'Tamper demonstration failed'
      setTamperMap((prev) => ({ ...prev, [passportId]: { loading: false, error: detail } }))
    }
  }

  const handleExportJson = async (passport: ConsequencePassport) => {
    setExportingId(passport.id)
    setExportError(null)
    try {
      const detail = await passportsApi.get(passport.id)
      const blob = new Blob([JSON.stringify(detail, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `passport-${passport.passport_number}.json`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
    } catch (err: any) {
      setExportError(err?.response?.data?.detail || err?.message || 'Failed to export Passport JSON.')
    } finally {
      setExportingId(null)
    }
  }

  const handleExportPdf = async (passport: ConsequencePassport) => {
    setPdfExportingId(passport.id)
    setExportError(null)
    try {
      const blob = await passportsApi.downloadPdf(passport.id)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `passport-${passport.passport_number}.pdf`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
    } catch (err: any) {
      setExportError(err?.response?.data?.detail || err?.message || 'Failed to download Passport PDF.')
    } finally {
      setPdfExportingId(null)
    }
  }

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-white flex items-center gap-2">
            <FileText className="w-5 h-5 text-indigo-400" />
            Cloud Consequence Passports (CCP)
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Verifiable, tamper-evident evidence artifacts issued for assessed infrastructure changes.
          </p>
        </div>
      </div>

      <ModuleGuide
        moduleLabel="Module 11 · Cloud Consequence Passport"
        basis="cryptographic"
        what="Packages change metadata, graph summary, cost, recovery proof, and risk findings into canonical JSON signed with HMAC-SHA256."
        why="Ensures deployment approvers review a complete, tamper-evident assessment snapshot rather than relying on verbal sign-offs."
        how="Click 'Verify Signature' to validate integrity, 'Download PDF' for sharing, or 'Test Tamper Detection' to see altered content fail."
      />

      {/* Overview Banner */}
      <div className="atlas-card p-5 border-indigo-500/20 bg-indigo-500/5">
        <div className="flex items-start gap-3">
          <Shield className="w-5 h-5 text-indigo-400 flex-shrink-0 mt-0.5" />
          <div className="text-xs text-indigo-200/90 leading-relaxed">
            <span className="font-semibold text-indigo-300">Cryptographic Tamper-Detection (<TermTooltip term="HMAC-SHA256" />):</span> Each Passport packages the Terraform diff, dependency graph metrics, blast radius, security findings, cost estimate, and recovery tests into canonical JSON sealed with SHA-256 and a server-side HMAC signature. If any stored field is altered without the secret signing key, verification immediately fails.
          </div>
        </div>
      </div>

      {exportError && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 text-xs text-red-300 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 flex-shrink-0" />
          <span>{exportError}</span>
        </div>
      )}

      {/* Passports List */}
      <div className="space-y-3">
        {isLoading ? (
          <div className="space-y-3">
            {[...Array(3)].map((_, i) => (
              <div key={i} className="atlas-card p-5">
                <div className="skeleton h-4 w-40 mb-2 rounded" />
                <div className="skeleton h-3 w-60 rounded" />
              </div>
            ))}
          </div>
        ) : isError ? (
          <div className="atlas-card p-8 text-center space-y-2 text-xs" data-testid="passports-error-state">
            <AlertTriangle className="w-7 h-7 text-red-400 mx-auto" />
            <p className="text-red-300 font-medium">Failed to load Consequence Passports</p>
            <p className="text-gray-500">{(error as Error)?.message || 'Backend API request failed.'}</p>
            <button type="button" onClick={() => refetch()} className="btn-secondary text-xs mx-auto">
              Retry
            </button>
          </div>
        ) : !passports || passports.length === 0 ? (
          <div className="atlas-card p-12 text-center text-gray-500">
            <FileText className="w-10 h-10 mx-auto mb-3 text-gray-600" />
            <h3 className="text-sm font-semibold text-gray-300 mb-1">No Passports Issued Yet</h3>
            <p className="text-xs text-gray-500 max-w-md mx-auto">
              Submit a Terraform plan in Change Intelligence to generate and issue your first cryptographically signed Consequence Passport.
            </p>
          </div>
        ) : (
          passports.map((passport: ConsequencePassport) => {
            const vState = verificationMap[passport.id]
            const tState = tamperMap[passport.id]

            return (
              <div
                key={passport.id}
                data-testid={`passport-card-${passport.id}`}
                className="atlas-card-hover p-5 flex flex-col gap-4 transition-all"
              >
                <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-sm font-bold text-white">
                        {passport.passport_number}
                      </span>
                      <span className="badge badge-healthy text-[10px]">
                        {passport.status.toUpperCase()}
                      </span>
                      <span className="text-xs text-gray-500 font-mono">v{passport.version}</span>
                    </div>
                    <div className="flex items-center gap-2 text-xs text-gray-500 flex-wrap">
                      <Hash className="w-3.5 h-3.5 text-gray-600" />
                      <span className="font-mono text-[11px] text-gray-400 truncate max-w-xs">
                        {passport.content_hash}
                      </span>
                      <span>•</span>
                      <span>
                        Issued{' '}
                        {passport.issued_at
                          ? formatDate(passport.issued_at)
                          : timeAgo(passport.created_at)}
                      </span>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      data-testid={`btn-verify-passport-${passport.id}`}
                      className="btn-secondary text-xs py-1.5 px-3 flex items-center gap-1.5"
                      onClick={() => handleVerify(passport.id)}
                      disabled={vState?.isLoading}
                    >
                      {vState?.isLoading ? (
                        <>
                          <Loader2 className="w-3.5 h-3.5 text-indigo-400 animate-spin" />
                          <span>Verifying...</span>
                        </>
                      ) : (
                        <>
                          <CheckCircle className="w-3.5 h-3.5 text-emerald-400" />
                          <span>Verify Signature</span>
                        </>
                      )}
                    </button>

                    <button
                      type="button"
                      data-testid={`btn-tamper-demo-${passport.id}`}
                      className="btn-secondary text-xs py-1.5 px-3 flex items-center gap-1.5 text-amber-300"
                      onClick={() => handleTamperDemo(passport.id)}
                      disabled={tState?.loading}
                      title="Simulate modifying risk score in memory without signing key to confirm verification rejects tampered data"
                    >
                      {tState?.loading ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <ShieldAlert className="w-3.5 h-3.5 text-amber-400" />
                      )}
                      <span>Test Tamper Detection</span>
                    </button>

                    <button
                      type="button"
                      data-testid={`btn-export-passport-pdf-${passport.id}`}
                      className="btn-secondary text-xs py-1.5 px-3 flex items-center gap-1.5"
                      onClick={() => handleExportPdf(passport)}
                      disabled={pdfExportingId === passport.id}
                    >
                      {pdfExportingId === passport.id ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <FileDown className="w-3.5 h-3.5 text-indigo-400" />
                      )}
                      <span>Download PDF</span>
                    </button>

                    <button
                      type="button"
                      data-testid={`btn-export-passport-${passport.id}`}
                      className="btn-primary text-xs py-1.5 px-3 flex items-center gap-1.5"
                      onClick={() => handleExportJson(passport)}
                      disabled={exportingId === passport.id}
                    >
                      {exportingId === passport.id ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <Download className="w-3.5 h-3.5" />
                      )}
                      <span>Export JSON</span>
                    </button>
                  </div>
                </div>

                {/* Verification Result Display */}
                {vState?.result && (
                  <div
                    data-testid={`verification-result-${passport.id}`}
                    className={cn(
                      'p-3 rounded-lg border text-xs flex items-start gap-2.5 transition-all',
                      vState.result.is_valid
                        ? 'bg-emerald-950/40 border-emerald-800/60 text-emerald-200'
                        : 'bg-red-950/40 border-red-800/60 text-red-200'
                    )}
                  >
                    {vState.result.is_valid ? (
                      <CheckCircle className="w-4 h-4 text-emerald-400 flex-shrink-0 mt-0.5" />
                    ) : (
                      <AlertTriangle className="w-4 h-4 text-red-400 flex-shrink-0 mt-0.5" />
                    )}
                    <div className="space-y-0.5">
                      <p className="font-semibold">
                        {vState.result.is_valid
                          ? 'Cryptographically Verified (HMAC-SHA256 Valid)'
                          : 'Cryptographic Verification Failed (Integrity Breach Detected)'}
                      </p>
                      <p className="text-[11px] opacity-90 font-mono">
                        {vState.result.is_valid
                          ? `Canonical payload matches content hash: ${vState.result.content_hash}`
                          : 'The computed content hash or signature does not match stored records. The payload may have been altered.'}
                      </p>
                    </div>
                  </div>
                )}

                {/* Tamper Detection Demo Result */}
                {tState?.result && (
                  <div
                    data-testid={`tamper-demo-result-${passport.id}`}
                    className="p-3.5 rounded-lg border border-amber-700/50 bg-amber-950/20 text-xs space-y-1.5"
                  >
                    <p className="font-semibold text-amber-300 flex items-center gap-1.5">
                      <ShieldAlert className="w-4 h-4" />
                      Tamper Verification Demonstration (Simulated Risk Score Edit → 0)
                    </p>
                    <p className="text-gray-300">{tState.result.explanation}</p>
                    <div className="font-mono text-[10px] text-gray-400 space-y-0.5 pt-1">
                      <div>Stored Hash   : {tState.result.stored_content_hash}</div>
                      <div>Tampered Hash : {tState.result.recomputed_tampered_hash}</div>
                      <div>Tampered Valid: <strong className="text-red-400">{String(tState.result.tampered_valid).toUpperCase()}</strong></div>
                    </div>
                  </div>
                )}

                {vState?.error && (
                  <div
                    data-testid={`verification-error-${passport.id}`}
                    className="p-3 rounded-lg border border-red-800/60 bg-red-950/40 text-red-200 text-xs flex items-start gap-2.5"
                  >
                    <XCircle className="w-4 h-4 text-red-400 flex-shrink-0 mt-0.5" />
                    <div>
                      <p className="font-semibold">Verification Request Failed</p>
                      <p className="text-[11px] opacity-90">{vState.error}</p>
                    </div>
                  </div>
                )}
              </div>
            )
          })
        )}
      </div>
    </div>
  )
}
