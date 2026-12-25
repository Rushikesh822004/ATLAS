/**
 * ATLAS Frontend — Utility Functions
 */
import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';
import { formatDistanceToNow, format } from 'date-fns';
import type { Severity, RiskLevel, ChangeStatus, ExperimentStatus } from '@/types';

/** Merge Tailwind classes safely */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** Format a date string to relative time */
export function timeAgo(dateString: string): string {
  try {
    return formatDistanceToNow(new Date(dateString), { addSuffix: true });
  } catch {
    return 'Unknown';
  }
}

/** Format a date string to human-readable */
export function formatDate(dateString: string): string {
  try {
    return format(new Date(dateString), 'MMM d, yyyy HH:mm');
  } catch {
    return 'Unknown';
  }
}

/** Format an ISO timestamp in the user's local timezone */
export function formatLocalDateTime(dateString?: string | null): string {
  if (!dateString) return 'Unknown';
  try {
    const parsed = new Date(dateString);
    if (Number.isNaN(parsed.getTime())) return 'Unknown';
    return parsed.toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return 'Unknown';
  }
}

/** Map severity to Tailwind badge class */
export function severityBadgeClass(severity: Severity | RiskLevel): string {
  const map: Record<string, string> = {
    critical: 'badge-critical',
    high: 'badge-high',
    medium: 'badge-medium',
    low: 'badge-low',
    info: 'badge-info',
  };
  return map[severity] || 'badge-info';
}

/** Map severity to color hex for charts */
export function severityColor(severity: Severity | RiskLevel): string {
  const map: Record<string, string> = {
    critical: '#ef4444',
    high: '#f97316',
    medium: '#eab308',
    low: '#3b82f6',
    info: '#6b7280',
  };
  return map[severity] || '#6b7280';
}

/** Map change status to display label and color */
export function changeStatusConfig(status: ChangeStatus) {
  const map: Record<ChangeStatus, { label: string; color: string; bg: string }> = {
    pending: { label: 'Pending', color: 'text-gray-400', bg: 'bg-gray-500/10' },
    analyzing: { label: 'Analyzing', color: 'text-blue-400', bg: 'bg-blue-500/10' },
    analyzed: { label: 'Analyzed', color: 'text-indigo-400', bg: 'bg-indigo-500/10' },
    approved: { label: 'Approved', color: 'text-emerald-400', bg: 'bg-emerald-500/10' },
    rejected: { label: 'Rejected', color: 'text-red-400', bg: 'bg-red-500/10' },
    deployed: { label: 'Deployed', color: 'text-green-400', bg: 'bg-green-500/10' },
    failed: { label: 'Failed', color: 'text-red-400', bg: 'bg-red-500/10' },
  };
  return map[status] || map.pending;
}

/** Map experiment status to display config */
export function experimentStatusConfig(status: ExperimentStatus) {
  const map: Record<ExperimentStatus, { label: string; color: string }> = {
    queued: { label: 'Queued', color: 'text-gray-400' },
    running: { label: 'Running', color: 'text-blue-400' },
    completed: { label: 'Completed', color: 'text-emerald-400' },
    failed: { label: 'Failed', color: 'text-red-400' },
    aborted: { label: 'Aborted', color: 'text-orange-400' },
  };
  return map[status] || map.queued;
}

/** Risk score to level mapping */
export function riskScoreToLevel(score: number): RiskLevel {
  if (score >= 60) return 'critical';
  if (score >= 30) return 'high';
  if (score >= 15) return 'medium';
  if (score >= 5) return 'low';
  return 'info';
}

/** Format bytes to human readable */
export function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

/** Format number with commas */
export function formatNumber(n: number): string {
  return n.toLocaleString();
}

function normalizeValidationMessage(msg: unknown): string {
  if (typeof msg !== 'string') return '';
  return msg.replace(/^Value error,\s*/i, '').trim();
}

/** Extract an understandable human-readable message from an Axios/API error. */
export function getApiErrorMessage(err: unknown, fallback = 'Request failed. Please try again.'): string {
  if (!err) return fallback;
  const anyErr = err as { response?: { data?: { detail?: unknown; message?: string } }; message?: string };
  const detail = anyErr?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail.trim();
  if (Array.isArray(detail) && detail.length > 0) {
    const messages = detail
      .map((item) => {
        if (typeof item === 'string') return item.trim();
        if (item && typeof item === 'object') {
          return normalizeValidationMessage((item as { msg?: unknown }).msg);
        }
        return '';
      })
      .filter(Boolean);
    if (messages.length > 0) return messages.join('; ');
  }
  if (detail && typeof detail === 'object') {
    const detailObj = detail as { msg?: unknown; message?: unknown };
    const extracted =
      normalizeValidationMessage(detailObj.msg) ||
      (typeof detailObj.message === 'string' ? detailObj.message.trim() : '');
    if (extracted) return extracted;
  }
  if (typeof anyErr?.response?.data?.message === 'string' && anyErr.response.data.message.trim()) {
    return anyErr.response.data.message.trim();
  }
  if (typeof anyErr?.message === 'string' && anyErr.message.trim()) {
    return anyErr.message.trim();
  }
  return fallback;
}

/** Format percentage */
export function formatPercent(n: number, decimals = 1): string {
  return `${n.toFixed(decimals)}%`;
}

/** Truncate text */
export function truncate(text: string, maxLength: number): string {
  if (text.length <= maxLength) return text;
  return `${text.substring(0, maxLength)}...`;
}

/** Resource category to icon name mapping */
export function resourceCategoryIcon(category: string): string {
  const map: Record<string, string> = {
    compute: 'Server',
    database: 'Database',
    storage: 'HardDrive',
    network: 'Network',
    security: 'Shield',
    identity: 'Key',
    load_balancer: 'GitMerge',
    cache: 'Zap',
    messaging: 'MessageSquare',
    monitoring: 'Activity',
    cdn: 'Globe',
    dns: 'Globe',
    other: 'Box',
  };
  return map[category] || 'Box';
}

