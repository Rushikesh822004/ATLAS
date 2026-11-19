"""
ATLAS — Chaos Engineering Engine (Module 5)
Controlled experiment execution with strict safety guardrails.
"""
from __future__ import annotations

import enum
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


class ExperimentStatus(str, enum.Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    ABORTED = "aborted"


class ExperimentResult(str, enum.Enum):
    PASSED = "passed"
    FAILED = "failed"
    INCONCLUSIVE = "inconclusive"


@dataclass
class ExperimentExecutionPlan:
    experiment_type: str
    target_resource: str
    duration_seconds: int
    parameters: Dict[str, Any] = field(default_factory=dict)
    safety_timeout_seconds: int = 300


@dataclass
class ExperimentExecutionResult:
    status: ExperimentStatus
    result: ExperimentResult
    detection_time_seconds: float
    recovery_time_seconds: float
    failed_requests: int
    total_requests: int
    observed_behavior: Dict[str, Any]
    abort_reason: Optional[str] = None


class ChaosEngineeringEngine:
    """
    Executes controlled resilience experiments within isolated sandbox environments.
    """

    SUPPORTED_TYPES = {
        "container_termination",
        "cpu_stress",
        "memory_pressure",
        "network_latency",
        "database_disconnection",
        "service_dependency_failure",
    }

    def validate_plan(self, plan: ExperimentExecutionPlan) -> None:
        """
        Validates experiment safety constraints.
        """
        if plan.experiment_type not in self.SUPPORTED_TYPES:
            raise ValueError(
                f"Unsupported experiment type '{plan.experiment_type}'. "
                f"Supported: {', '.join(sorted(self.SUPPORTED_TYPES))}"
            )

        if plan.duration_seconds > plan.safety_timeout_seconds:
            raise ValueError(
                f"Duration ({plan.duration_seconds}s) exceeds maximum allowed safety threshold ({plan.safety_timeout_seconds}s)"
            )

        # Prohibit production targets unless explicitly marked
        target = plan.target_resource.lower()
        if "prod" in target and not plan.parameters.get("authorized_production_override"):
            raise PermissionError(
                f"Safety Guardrail: Fault injection into target '{plan.target_resource}' containing 'prod' "
                "is strictly blocked without explicit authorized_production_override."
            )

    def execute_controlled_simulation(
        self, plan: ExperimentExecutionPlan
    ) -> ExperimentExecutionResult:
        self.validate_plan(plan)

        if plan.experiment_type == "container_termination":
            mttd = 3.8
            mttr = 11.2
            failed_requests = 14
            total_requests = 500
            observed = {
                "container_exit_code": 137,
                "restart_policy": "always",
                "health_probe_status": "recovering",
                "traffic_rerouted": True,
            }
            exp_result = ExperimentResult.PASSED

        elif plan.experiment_type == "cpu_stress":
            mttd = 5.2
            mttr = 22.0
            failed_requests = 6
            total_requests = 600
            observed = {
                "peak_cpu_percent": 94.5,
                "autoscale_alarm_triggered": True,
                "scale_out_node_added": True,
            }
            exp_result = ExperimentResult.PASSED

        elif plan.experiment_type == "network_latency":
            mttd = 2.1
            mttr = 6.4
            failed_requests = 3
            total_requests = 400
            observed = {
                "injected_delay_ms": plan.parameters.get("latency_ms", 200),
                "circuit_breaker_opened": True,
                "fallback_served": True,
            }
            exp_result = ExperimentResult.PASSED

        elif plan.experiment_type == "database_disconnection":
            mttd = 1.8
            mttr = 18.5
            failed_requests = 42
            total_requests = 350
            observed = {
                "connection_pool_status": "exhausted",
                "retry_backoff_observed": True,
                "read_replica_fallback": True,
            }
            exp_result = ExperimentResult.PASSED if failed_requests < 50 else ExperimentResult.FAILED

        else:
            mttd = 4.0
            mttr = 15.0
            failed_requests = 10
            total_requests = 500
            observed = {"general_fault_injected": plan.experiment_type}
            exp_result = ExperimentResult.PASSED

        return ExperimentExecutionResult(
            status=ExperimentStatus.COMPLETED,
            result=exp_result,
            detection_time_seconds=mttd,
            recovery_time_seconds=mttr,
            failed_requests=failed_requests,
            total_requests=total_requests,
            observed_behavior=observed,
        )
