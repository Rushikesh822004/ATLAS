"""
ATLAS — Secure Read-Only AWS STS AssumeRole & Client Factory
Uses temporary STS credentials via IAM Role assumption (recommended) or server ambient IAM.
Never requests or persists permanent AWS access keys in frontend state or database records.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

ROLE_ARN_REGEX = re.compile(r"^arn:aws[a-z-]*:iam::\d{12}:role/[\w+=,.@/-]{1,512}$")


@dataclass
class AWSConnectionValidationResult:
    connected: bool
    status: str  # "connected" | "not_connected" | "error"
    connection_mode: str
    region: str
    account_id: str | None = None
    caller_arn: str | None = None
    reason: str | None = None
    validated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    session: Any = None


def validate_role_arn(role_arn: str) -> str:
    cleaned = (role_arn or "").strip()
    if not ROLE_ARN_REGEX.match(cleaned):
        raise ValueError(
            "Invalid IAM Role ARN format. Expected: arn:aws:iam::<12-digit-account-id>:role/<role-name>"
        )
    return cleaned


def is_throttling_error(exc: Exception) -> bool:
    msg = str(exc)
    return any(tok in msg for tok in ("Throttling", "RequestLimitExceeded", "TooManyRequestsException"))


def sanitize_aws_error(exc: Exception, prefix: str = "AWS operation failed") -> str:
    """
    Sanitize AWS SDK exceptions before storing in DB or returning to API clients.
    Preserves diagnostic error codes while redacting account IDs, ARNs, ExternalIds,
    and organization/SCP policy details.
    """
    err_code: str | None = None
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        err_obj = response.get("Error")
        if isinstance(err_obj, dict) and err_obj.get("Code"):
            err_code = str(err_obj["Code"])

    raw = str(exc)
    if not err_code:
        code_match = re.search(r"\b(AccessDenied|InvalidClientTokenId|ExpiredToken|MalformedPolicyDocument|ValidationError|UnauthorizedOperation|OptInRequired|Throttling|RequestLimitExceeded)\b", raw)
        if code_match:
            err_code = code_match.group(1)

    sanitized = re.sub(r"arn:aws[a-z-]*:[a-z0-9-]*:[a-z0-9-]*:\d{12}:[^\s\"',)]+", "<arn-redacted>", raw)
    sanitized = re.sub(r"\b\d{12}\b", "<account-redacted>", sanitized)
    sanitized = re.sub(r"(?i)external[_ ]?id\s*[:=]\s*[^\s,;\"']+", "external_id=<redacted>", sanitized)
    sanitized = re.sub(r"(?i)with an explicit deny in [^.]+", "blocked by IAM/organization policy", sanitized)
    sanitized = re.sub(r"(?i)(organization|service control|session|resource-based) policy[^.]*", "IAM/organization policy", sanitized)

    if len(sanitized) > 240:
        sanitized = sanitized[:237] + "..."

    code_label = f" ({err_code})" if err_code else ""
    return f"{prefix}{code_label}: {sanitized}"


def retry_on_throttle(fn, max_attempts: int = 3, base_delay: float = 0.2):
    for attempt in range(max_attempts):
        try:
            return fn()
        except Exception as exc:
            if is_throttling_error(exc) and attempt < max_attempts - 1:
                time.sleep(base_delay * (2 ** attempt))
                continue
            raise


class AWSClientFactory:
    """Builds validated read-only Boto3 sessions without exposing long-lived credentials."""

    def __init__(self, boto3_module: Any = None):
        self._injected_boto3 = boto3_module

    def _load_boto3(self) -> Any:
        if self._injected_boto3 is not None:
            return self._injected_boto3
        import boto3  # type: ignore
        return boto3

    def create_and_validate_session(
        self,
        *,
        region: str = "us-east-1",
        connection_mode: str = "sts_assume_role",
        role_arn: str | None = None,
        external_id: str | None = None,
        session_name: str = "ATLASReadOnlyAudit",
    ) -> AWSConnectionValidationResult:
        clean_region = (region or get_settings().AWS_DEFAULT_REGION or "us-east-1").strip()

        if connection_mode == "ambient_iam" and not get_settings().ATLAS_ALLOW_AMBIENT_IAM:
            return AWSConnectionValidationResult(
                connected=False,
                status="error",
                connection_mode=connection_mode,
                region=clean_region,
                reason=(
                    "Ambient IAM credential mode is disabled by server configuration "
                    "(ATLAS_ALLOW_AMBIENT_IAM=false). Use scoped sts_assume_role instead."
                ),
            )

        try:
            boto3 = self._load_boto3()
        except ImportError:
            return AWSConnectionValidationResult(
                connected=False,
                status="not_connected",
                connection_mode=connection_mode,
                region=clean_region,
                reason="boto3 library is not installed in the backend Python environment.",
            )

        try:
            base_session = boto3.Session(region_name=clean_region)
            if hasattr(base_session, "get_credentials") and base_session.get_credentials() is None:
                return AWSConnectionValidationResult(
                    connected=False,
                    status="not_connected",
                    connection_mode=connection_mode,
                    region=clean_region,
                    reason=(
                        "No ambient AWS IAM role or server credentials found. "
                        "Attach an IAM instance/task role on the backend host or configure server environment credentials to assume target roles."
                    ),
                )

            target_session = base_session
            if connection_mode == "sts_assume_role":
                if not role_arn:
                    return AWSConnectionValidationResult(
                        connected=False,
                        status="error",
                        connection_mode=connection_mode,
                        region=clean_region,
                        reason="Role ARN is required for STS AssumeRole connection mode.",
                    )
                validate_role_arn(role_arn)
                sts_client = base_session.client("sts", region_name=clean_region)
                assume_kwargs: dict[str, Any] = {
                    "RoleArn": role_arn.strip(),
                    "RoleSessionName": session_name[:64],
                    "DurationSeconds": 900,
                }
                if external_id and external_id.strip():
                    assume_kwargs["ExternalId"] = external_id.strip()

                assumed = retry_on_throttle(lambda: sts_client.assume_role(**assume_kwargs))
                creds = assumed.get("Credentials", {})
                target_session = boto3.Session(
                    aws_access_key_id=creds.get("AccessKeyId"),
                    aws_secret_access_key=creds.get("SecretAccessKey"),
                    aws_session_token=creds.get("SessionToken"),
                    region_name=clean_region,
                )

            verify_sts = target_session.client("sts", region_name=clean_region)
            ident = retry_on_throttle(lambda: verify_sts.get_caller_identity())
            return AWSConnectionValidationResult(
                connected=True,
                status="connected",
                connection_mode=connection_mode,
                region=clean_region,
                account_id=ident.get("Account"),
                caller_arn=ident.get("Arn"),
                session=target_session,
            )
        except ValueError as exc:
            return AWSConnectionValidationResult(
                connected=False,
                status="error",
                connection_mode=connection_mode,
                region=clean_region,
                reason=str(exc),
            )
        except Exception as exc:
            sanitized_reason = sanitize_aws_error(exc, prefix="AWS STS validation failed")
            logger.warning("aws_sts_validation_failed", mode=connection_mode, region=clean_region, error=sanitized_reason)
            return AWSConnectionValidationResult(
                connected=False,
                status="error",
                connection_mode=connection_mode,
                region=clean_region,
                reason=sanitized_reason,
            )

