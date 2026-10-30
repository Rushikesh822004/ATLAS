import { useState } from 'react'
import { Settings, Shield, Key, Database, Bell, CheckCircle } from 'lucide-react'
import { useAuthStore } from '@/app/store'

export function SettingsPage() {
  const { user } = useAuthStore()
  const [awsRegion, setAwsRegion] = useState('us-east-1')
  const [saved, setSaved] = useState(false)

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault()
    setSaved(true)
    setTimeout(() => setSaved(false), 3000)
  }

  return (
    <div className="p-6 max-w-4xl mx-auto space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-xl font-bold text-white flex items-center gap-2">
          <Settings className="w-5 h-5 text-gray-400" />
          Platform Settings
        </h1>
        <p className="text-sm text-gray-500 mt-0.5">
          Configure environment preferences, AWS credentials, and governance policies.
        </p>
      </div>

      {saved && (
        <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs flex items-center gap-2">
          <CheckCircle className="w-4 h-4 flex-shrink-0" />
          Settings updated successfully.
        </div>
      )}

      {/* Account Profile */}
      <div className="atlas-card p-5 space-y-4">
        <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
          <Shield className="w-4 h-4 text-indigo-400" /> User Profile & Role
        </h2>
        <div className="grid grid-cols-2 gap-4 text-xs">
          <div>
            <span className="text-gray-500 block mb-1">Full Name</span>
            <span className="text-gray-200 font-medium">{user?.full_name || 'System Operator'}</span>
          </div>
          <div>
            <span className="text-gray-500 block mb-1">Email Address</span>
            <span className="text-gray-200 font-medium">{user?.email || 'admin@atlas.local'}</span>
          </div>
          <div>
            <span className="text-gray-500 block mb-1">Role / Permissions</span>
            <span className="badge badge-info capitalize">{user?.role || 'admin'}</span>
          </div>
          <div>
            <span className="text-gray-500 block mb-1">Session ID</span>
            <span className="font-mono text-gray-400">{user?.id || 'local-root'}</span>
          </div>
        </div>
      </div>

      {/* AWS Integration Settings */}
      <form onSubmit={handleSave} className="atlas-card p-5 space-y-4">
        <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
          <Key className="w-4 h-4 text-amber-400" /> AWS Provider Configuration
        </h2>
        <p className="text-xs text-gray-400">
          Configure read-only AWS integration for live topology discovery and CloudWatch metrics. Credentials are never written to disk unencrypted.
        </p>

        <div className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1">Default AWS Region</label>
            <select
              value={awsRegion}
              onChange={(e) => setAwsRegion(e.target.value)}
              className="input text-xs"
            >
              <option value="us-east-1">US East (N. Virginia) [us-east-1]</option>
              <option value="us-west-2">US West (Oregon) [us-west-2]</option>
              <option value="eu-west-1">EU (Ireland) [eu-west-1]</option>
              <option value="eu-central-1">EU (Frankfurt) [eu-central-1]</option>
              <option value="ap-southeast-1">Asia Pacific (Singapore) [ap-southeast-1]</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1">AWS S3 Passport Storage Bucket</label>
            <input
              type="text"
              placeholder="atlas-consequence-passports-prod"
              className="input text-xs"
              defaultValue="atlas-consequence-passports"
            />
          </div>
        </div>

        <div className="pt-2">
          <button type="submit" className="btn-primary text-xs py-1.5 px-4">
            Save Preferences
          </button>
        </div>
      </form>

      {/* Governance & Safety Guardrails */}
      <div className="atlas-card p-5 space-y-3">
        <h2 className="text-sm font-semibold text-gray-200 flex items-center gap-2">
          <Database className="w-4 h-4 text-emerald-400" /> Governance Policies
        </h2>
        <div className="space-y-2 text-xs">
          <div className="flex items-center justify-between p-2 rounded bg-gray-950">
            <div>
              <p className="font-medium text-gray-200">Require Dual-Approval for High-Risk Changes</p>
              <p className="text-[11px] text-gray-500">Changes with risk score &gt; 60 require two separate reviewer signatures.</p>
            </div>
            <span className="badge badge-healthy">ENFORCED</span>
          </div>

          <div className="flex items-center justify-between p-2 rounded bg-gray-950">
            <div>
              <p className="font-medium text-gray-200">Block Untested Database Deletions</p>
              <p className="text-[11px] text-gray-500">Plans dropping RDS or DynamoDB tables require verified snapshot proof.</p>
            </div>
            <span className="badge badge-healthy">ENFORCED</span>
          </div>
        </div>
      </div>
    </div>
  )
}
