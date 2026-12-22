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
// Infrastructure & Memory (Module 10)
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
  tenant_id?: string;
  name: string;
  version: string;
  description: string | null;
  checksum: string;
  captured_at: string;
  resource_count: number;
  source_type?: 'aws_live_discovery' | 'seeded_demo' | string;
  discovery_status?: 'completed' | 'partial' | 'error' | 'demo' | string | null;
  account_id?: string | null;
  region?: string | null;
}

export interface MemoryHistoryItem {
  change_id: string;
  title: string;
  status: ChangeStatus;
  revision_number: number;
  is_active_revision: boolean;
  created_by: string;
  created_at: string;
  risk_score: number | null;
  risk_level: string;
  findings_count: number;
  passport_number: string | null;
  passport_status: string | null;
  summary: Record<string, unknown>;
}

export interface AssessmentComparison {
  base: {
    id: string;
    title: string;
    risk_score: number;
    risk_level: string;
    estimated_monthly_delta: number;
    security_findings: number;
  };
  target: {
    id: string;
    title: string;
    risk_score: number;
    risk_level: string;
    estimated_monthly_delta: number;
    security_findings: number;
  };
  deltas: {
    risk_score_delta: number;
    monthly_cost_delta_diff: number;
    added_resources: string[];
    removed_resources: string[];
    shared_resources_count: number;
  };
}

export interface AuditEventItem {
  id: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  actor: string;
  before_state: Record<string, unknown> | null;
  after_state: Record<string, unknown> | null;
  occurred_at: string;
}

// ─────────────────────────────────────────────
// Changes & Scenarios (Module 01)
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
  revision_number?: number;
  is_active_revision?: boolean;
}

export interface ChangeRequestDetail extends ChangeRequest {
  parsed_changes: ParsedPlan;
  assessment: Assessment | null;
  passport?: ConsequencePassport | null;
}

export interface DemoScenario {
  id: string;
  code: string;
  title: string;
  category: string;
  summary: string;
  expected_risk: string;
  what_changed: string;
  terraform_plan: Record<string, unknown>;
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
  before_config?: Record<string, unknown> | null;
  after_config?: Record<string, unknown> | null;
  dependencies?: { target: string; source: string; attribute: string }[];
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
// Assessments & Risk (Module 03)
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
  dependency_graph?: GraphTopology;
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
// Graph (Module 02)
// ─────────────────────────────────────────────
export interface GraphNode {
  id: string;
  type: string;
  category: string;
  action: string;
  is_critical: boolean;
  is_destructive: boolean;
  is_spof: boolean;
  is_topological_chokepoint?: boolean;
  criticality_reason?: string;
  upstream?: string[];
  downstream?: string[];
  resource_id?: string;
  resource_name?: string;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  relationship: string;
  weight: number;
  is_inferred?: boolean;
  label?: string;
  reason?: string;
  source_field?: string;
}

export interface GraphTopology {
  nodes: GraphNode[];
  edges: GraphEdge[];
  direction_convention?: string;
  metrics: {
    node_count: number;
    edge_count: number;
    density: number;
    is_dag: boolean;
    inferred_edge_count?: number;
    explicit_edge_count?: number;
    connected_components?: number;
  };
  single_points_of_failure: string[];
  critical_paths?: string[][];
  topological_chokepoints?: string[];
  spof_note?: string;
  inferred_relationships_count?: number;
  explicit_relationships_count?: number;
  connected_components: number;
}

// ─────────────────────────────────────────────
// Chaos Experiments & Recovery Proof (Modules 05 & 06)
// ─────────────────────────────────────────────
export type ExperimentStatus = 'queued' | 'running' | 'completed' | 'failed' | 'aborted';
export type ExperimentResult = 'passed' | 'failed' | 'inconclusive';

export interface ChaosExperiment {
  id: string;
  experiment_id?: string;
  name: string;
  type: string;
  target?: string;
  change_request_id?: string | null;
  status: ExperimentStatus;
  result: ExperimentResult | null;
  mttd_seconds?: number | null;
  mttr_seconds?: number | null;
  failed_requests?: number | null;
  created_at: string;
  execution_mode?: string;
  is_simulated?: boolean;
  availability_percent?: number | null;
  objective_met?: boolean | null;
  rto_compliant?: boolean | null;
  rpo_compliant?: boolean | null;
  observed_behavior?: Record<string, unknown>;
}

export interface ChaosSandboxStatus {
  available: boolean;
  docker_version: string | null;
  reason: string;
}

export interface RecoveryObjective {
  id: string;
  service_name: string;
  max_mttd_seconds: number;
  max_mttr_seconds: number;
  min_availability_percent: number;
  created_at: string;
}

export interface RecoveryEvidenceItem {
  id: string;
  experiment_id: string;
  mttd_seconds: number | null;
  mttr_seconds: number | null;
  availability_percent: number | null;
  success_rate: number | null;
  objective_met: boolean;
  rto_compliant: boolean;
  rpo_compliant: boolean;
  raw_metrics: Record<string, unknown>;
  recorded_at: string;
  execution_mode: string;
  is_simulated: boolean;
  disclosure: string;
}

// ─────────────────────────────────────────────
// Resilience Debt & Security (Modules 07 & 09)
// ─────────────────────────────────────────────
export type DebtStatus = 'open' | 'in_progress' | 'resolved' | 'accepted';

export interface ResilienceDebtItem {
  id: string;
  change_request_id?: string | null;
  title: string;
  description: string;
  severity: Severity;
  evidence: Record<string, unknown>;
  affected_resources: string[];
  suggested_remediation: string;
  owner: string | null;
  status: DebtStatus;
  resolved_at: string | null;
  accepted_at?: string | null;
  created_at: string;
}

export interface SecurityFindingItem {
  id: string;
  change_request_id?: string | null;
  check_id: string;
  title: string;
  description: string;
  severity: Severity;
  affected_resources: string[];
  evidence: Record<string, unknown>;
  remediation: string;
  is_resolved: boolean;
  found_at: string;
  created_at?: string;
}

export interface SimulationScenarioItem {
  id: string;
  name: string;
  description: string | null;
  status: string;
  created_at: string;
  comparison_result: Record<string, unknown>;
}

// ─────────────────────────────────────────────
// Passports & Governance (Modules 11 & 12)
// ─────────────────────────────────────────────
export type PassportStatus = 'draft' | 'issued' | 'approved' | 'rejected' | 'superseded';

export interface ConsequencePassport {
  id: string;
  change_request_id?: string | null;
  passport_number: string;
  version: string;
  status: PassportStatus;
  content_hash: string;
  signature?: string;
  content?: Record<string, unknown>;
  issued_at: string | null;
  created_at: string;
}

export interface MinimalVerificationResponse {
  passport_number: string;
  status: string;
  is_valid: boolean;
  content_hash: string;
  issued_at: string | null;
}

export interface TamperVerificationResult {
  passport_number: string;
  original_valid: boolean;
  tampered_valid: boolean;
  stored_content_hash: string;
  recomputed_tampered_hash: string;
  hashes_match: boolean;
  explanation: string;
}

export interface GovernanceEligibility {
  change_id: string;
  change_title?: string;
  change_status?: string;
  passport_id?: string | null;
  passport_number?: string | null;
  passport_status?: string | null;
  decision: 'ELIGIBLE' | 'BLOCKED' | string;
  is_eligible: boolean;
  risk_level: string;
  risk_score: number;
  approvals_required: number;
  approvals_received: number;
  blocking_reasons: string[];
  warnings: string[];
}

export interface GovernanceApprovalRecord {
  id: string;
  passport_id: string;
  passport_number?: string | null;
  change_request_id?: string | null;
  decision: 'approved' | 'rejected' | 'conditional' | string;
  comments: string | null;
  reviewer_name: string;
  reviewer_role?: string;
  decided_at: string;
}

// ─────────────────────────────────────────────
// Cost Intelligence (Module 08)
// ─────────────────────────────────────────────
export type CostAnomaly = string;
export type RightsizingRecommendation = string;

export interface CostSummaryBreakdownItem {
  address: string;
  resource_type: string;
  action: string;
  monthly_cost: number;
  hourly_cost?: number;
  monthly_delta: number;
  rate_known?: boolean;
  price_status?: 'ESTIMATED' | 'ZERO_FIXED_COST' | 'UNKNOWN' | string;
  pricing_mode?: string;
  notes: string;
}

export interface CostBreakdownItem {
  address: string;
  resource_type: string;
  action: string;
  cost_before: number;
  cost_after: number;
  delta: number;
  hourly_cost_before?: number;
  hourly_cost_after?: number;
  rate_known?: boolean;
  price_status?: 'ESTIMATED' | 'ZERO_FIXED_COST' | 'UNKNOWN' | string;
  pricing_mode?: string;
  notes: string;
  monthly_cost?: number;
  monthly_delta?: number;
}

export interface CostSummaryResponse {
  change_id?: string | null;
  change_title?: string | null;
  region?: string;
  available_regions?: string[];
  total_estimated_monthly: number;
  total_estimated_hourly?: number;
  monthly_net_delta: number;
  hourly_net_delta?: number;
  currency: string;
  pricing_mode?: string;
  pricing_source: string;
  retrieved_at?: string;
  metadata?: Record<string, unknown>;
  anomalies: CostAnomaly[];
  rightsizing_recommendations: RightsizingRecommendation[];
  breakdown: CostSummaryBreakdownItem[];
}

export interface ChangeCostReport {
  change_id: string;
  region?: string;
  total_monthly_before: number;
  total_monthly_after: number;
  monthly_net_delta: number;
  total_hourly_before?: number;
  total_hourly_after?: number;
  hourly_net_delta?: number;
  percentage_change: number;
  pricing_mode?: string;
  pricing_source?: string;
  retrieved_at?: string;
  anomalies: CostAnomaly[];
  rightsizing_recommendations: RightsizingRecommendation[];
  items: CostBreakdownItem[];
}

export interface ActualBillingResponse {
  available: boolean;
  pricing_mode: string;
  period_start?: string;
  period_end?: string;
  total_usd: number | null;
  services: { service: string; cost_usd: number }[];
  reason?: string;
  retrieved_at?: string;
}

// ─────────────────────────────────────────────
// AWS Integration & Monitoring
// ─────────────────────────────────────────────
export interface AWSConnectionItem {
  id: string;
  name: string;
  account_id: string | null;
  role_arn: string | null;
  has_external_id: boolean;
  region: string;
  connection_mode: 'sts_assume_role' | 'ambient_iam' | string;
  status: 'not_connected' | 'connected' | 'error' | string;
  last_validated_at: string | null;
  last_error: string | null;
  service_permissions: Record<string, { status: string; count?: number; error?: string }>;
  created_at: string;
}

export interface AWSConnectionsResponse {
  overall_status: 'CONNECTED' | 'NOT CONNECTED' | string;
  connections: AWSConnectionItem[];
  security_note: string;
}

export interface AWSDiscoveryResult {
  status: string;
  snapshot_id: string;
  snapshot_name: string;
  account_id: string;
  region: string;
  resources_discovered: number;
  availability_zones: string[];
  service_permissions: Record<string, { status: string; count?: number; error?: string }>;
  security_findings_added: number;
}

export interface CloudWatchMetricsResponse {
  measurement_type: 'LIVE METRICS' | 'UNAVAILABLE METRICS' | string;
  reason?: string;
  region?: string;
  lookback_minutes?: number;
  metrics: {
    namespace: string;
    metric_name: string;
    resource_id: string;
    average: number;
    maximum: number;
    unit: string;
    timestamp: string;
    measurement_type: string;
  }[];
  errors?: string[];
  collected_at: string;
}

export interface GovernancePolicyConfig {
  risk_thresholds: Record<string, number>;
  dual_approval_min_risk_score: number;
  dual_approval_levels: string[];
  single_approval_count: number;
  dual_approval_count: number;
  block_on_unresolved_critical_or_high_security: boolean;
  require_issued_passport: boolean;
  notes: string;
}

// ─────────────────────────────────────────────
// Dashboard & Health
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

export interface PlatformSettings {
  tenant_id: string;
  default_region: string;
  require_change_description: boolean;
  allow_engineer_simulations: boolean;
  updated_at: string | null;
  policy: GovernancePolicyConfig;
}

export interface HealthResponse {
  status: 'healthy' | 'degraded' | 'unhealthy';
  version: string;
  environment: string;
  timestamp: string;
  services: Record<string, { status: string; latency_ms?: number; details?: string }>;
}

export interface ApiError {
  detail: string | { msg: string; type: string }[];
  status?: number;
}
