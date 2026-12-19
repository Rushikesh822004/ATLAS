import { HelpCircle } from 'lucide-react'
import { cn } from '@/utils'

export type DataBasis =
  | 'live_db'
  | 'rule_based'
  | 'static_estimate'
  | 'simulated'
  | 'simulated_or_sandbox'
  | 'cryptographic'

const BASIS_CONFIG: Record<DataBasis, { label: string; badgeClass: string }> = {
  live_db: {
    label: 'LIVE DATABASE RECORDS',
    badgeClass: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20',
  },
  rule_based: {
    label: 'RULE-BASED DETERMINISTIC ANALYSIS',
    badgeClass: 'bg-indigo-500/10 text-indigo-300 border-indigo-500/20',
  },
  static_estimate: {
    label: 'STATIC CATALOG ESTIMATE (NOT LIVE BILLING)',
    badgeClass: 'bg-amber-500/10 text-amber-300 border-amber-500/20',
  },
  simulated: {
    label: 'SIMULATED MODEL ESTIMATE',
    badgeClass: 'bg-amber-500/10 text-amber-300 border-amber-500/20',
  },
  simulated_or_sandbox: {
    label: 'MODE A SIMULATED / MODE B LOCAL SANDBOX',
    badgeClass: 'bg-amber-500/10 text-amber-300 border-amber-500/20',
  },
  cryptographic: {
    label: 'SHA-256 + SERVER HMAC TAMPER-EVIDENT',
    badgeClass: 'bg-indigo-500/10 text-indigo-300 border-indigo-500/20',
  },
}

export function ModuleGuide({
  moduleLabel,
  basis,
  what,
  why,
  how,
}: {
  moduleLabel: string
  basis: DataBasis
  what: string
  why: string
  how: string
}) {
  const cfg = BASIS_CONFIG[basis]

  return (
    <div
      className="p-3.5 rounded-lg bg-gray-900/70 border border-gray-800 space-y-2.5 text-xs"
      data-testid="module-guide"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 font-semibold text-gray-200">
          <HelpCircle className="w-3.5 h-3.5 text-indigo-400" />
          Quick Guide — {moduleLabel}
        </span>
        <span
          className={cn('text-[10px] font-mono px-2 py-0.5 rounded border', cfg.badgeClass)}
          data-testid="module-data-basis"
        >
          {cfg.label}
        </span>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 text-[11px] leading-relaxed">
        <div className="p-2.5 rounded bg-gray-950/70 border border-gray-800/80">
          <span className="font-semibold text-indigo-300 block mb-0.5">What it does</span>
          <span className="text-gray-400">{what}</span>
        </div>
        <div className="p-2.5 rounded bg-gray-950/70 border border-gray-800/80">
          <span className="font-semibold text-amber-300 block mb-0.5">Why it matters</span>
          <span className="text-gray-400">{why}</span>
        </div>
        <div className="p-2.5 rounded bg-gray-950/70 border border-gray-800/80">
          <span className="font-semibold text-emerald-300 block mb-0.5">How to use it</span>
          <span className="text-gray-400">{how}</span>
        </div>
      </div>
    </div>
  )
}

