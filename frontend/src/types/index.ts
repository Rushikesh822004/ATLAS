/**
 * ATLAS Frontend — Global TypeScript Types
 */

// ─────────────────────────────────────────────
// Auth
// ─────────────────────────────────────────────
export interface User {
  id: string;
  email: string;
  full_name: string;
  role: 'admin' | 'engineer' | 'reviewer' | 'viewer';
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

// ─────────────────────────────────────────────
// Infrastructure
// ─────────────────────────────────────────────
export interface InfrastructureResource {
  id: string;
  resource_type: string;
  resource_id: string;
  resource_name: string;
  provider: string;
  region: string | null;
  health_status: 'healthy' | 'degraded' | 'critical' | 'unknown';
  tags: Record<string, string>;
}

export interface InfrastructureSnapshot {
  id: string;
  name: string;
  version: string;
  description: string | null;
  checksum: string;
  captured_at: string;
  resource_count: number;
}

// ─────────────────────────────────────────────
// Changes
// ─────────────────────────────────────────────
export type ChangeStatus =
  | 'pending'
  | 'analyzing'
  | 'analyzed'
  | 'approved'
  | 'rejected'
  | 'deployed'
  | 'failed';

export interface ChangeRequest {
  id: string;
  title: string;
  description: string | null;
  status: ChangeStatus;
  created_at: string;
  updated_at: string;
}

export interface ChangeRequestDetail extends ChangeRequest {
  parsed_changes: ParsedPlan;
  assessment: Assessment | null;
}

// ─────────────────────────────────────────────
// Terraform Plan
// ─────────────────────────────────────────────
export interface ParsedResource {
  address: string;
  resource_type: string;
  resource_name: string;
  provider: string;
  action: 'create' | 'update' | 'delete' | 'replace' | 'no-op';
  category: string;
  is_destructive: boolean;
  is_sensitive: boolean;
  changes: Record<string, unknown>;
}

export interface ParsedPlan {
  format_version: string;
  terraform_version: string;
  checksum: string;
  summary: {
    total_resources: number;
    total_changes: number;
    destructive_changes: number;
    by_action: Record<string, number>;
    by_category: Record<string, number>;
  };
  resources: ParsedResource[];
}

// ─────────────────────────────────────────────
// Assessments & Risk
// ─────────────────────────────────────────────
export type Severity = 'critical' | 'high' | 'medium' | 'low' | 'info';
export type RiskLevel = 'critical' | 'high' | 'medium' | 'low' | 'info';

export interface RiskFinding {
  id: string;
  category: string;
  severity: Severity;
  title: string;
  description: string;
  evidence: Record<string, unknown>;
  affected_resources: string[];
  confidence: number;
  recommended_action: string;
}

export interface Assessment {
  id: string;
  risk_score: number;
  risk_level: RiskLevel;
  summary: {
    total_resources_changed: number;
    destructive_changes: number;
    finding_counts: Record<Severity, number>;
    security_finding_count: number;
    analysis_method: string;
    analysis_note: string;
  };
  blast_radius: Record<string, BlastRadiusEntry>;
  risk_findings: RiskFinding[];
  assessed_at: string;
}

export interface BlastRadiusEntry {
  direct_dependents: string[];
  total_affected: number;
  affected_resources: string[];
  critical_resources_affected: string[];
  estimated_severity: Severity;
}

// ─────────────────────────────────────────────
// Graph
// ─────────────────────────────────────────────
export interface GraphNode {
  id: string;
  type: string;
  category: string;
  action: string;
  is_critical: boolean;
  is_destructive: boolean;
  is_spof: boolean;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  relationship: string;
  weight: number;
}

export interface GraphTopology {
  nodes: GraphNode[];
  edges: GraphEdge[];
  metrics: {
    node_count: number;
    edge_count: number;
    density: number;
    is_dag: boolean;
  };
  single_points_of_failure: string[];
  connected_components: number;
}

// ─────────────────────────────────────────────
// Chaos Experiments
// ─────────────────────────────────────────────
export type ExperimentStatus = 'queued' | 'running' | 'completed' | 'failed' | 'aborted';
export type ExperimentResult = 'passed' | 'failed' | 'inconclusive';

export interface ChaosExperiment {
  id: string;
  name: string;
  type: string;
  status: ExperimentStatus;
  result: ExperimentResult | null;
  created_at: string;
}

// ─────────────────────────────────────────────
// Passports
// ─────────────────────────────────────────────
export type PassportStatus = 'draft' | 'issued' | 'approved' | 'rejected' | 'superseded';

export interface ConsequencePassport {
  id: string;
  passport_number: string;
  version: string;
  status: PassportStatus;
  content_hash: string;
  issued_at: string | null;
  created_at: string;
}

// ─────────────────────────────────────────────
// Dashboard
// ─────────────────────────────────────────────
export interface DashboardStats {
  total_resources: number;
  healthy_resources: number;
  critical_resources: number;
  total_changes: number;
  pending_changes: number;
  active_experiments: number;
  open_resilience_debt: number;
  security_findings: number;
  recent_changes: ChangeRequest[];
  risk_distribution: Record<RiskLevel, number>;
}

// ─────────────────────────────────────────────
// Health
// ─────────────────────────────────────────────
export interface HealthResponse {
  status: 'healthy' | 'degraded' | 'unhealthy';
  version: string;
  environment: string;
  timestamp: string;
  services: Record<string, { status: string; latency_ms?: number; details?: string }>;
}

// ─────────────────────────────────────────────
// API Errors
// ─────────────────────────────────────────────
export interface ApiError {
  detail: string | { msg: string; type: string }[];
  status?: number;
}

