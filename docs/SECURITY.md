# ATLAS — Security Model & Threat Mitigation Matrix

## 1. Principles
- **Least Privilege Access (POLP)**: Role-based authorization enforced across all API routes (`admin`, `engineer`, `reviewer`, `viewer`).
- **Zero Arbitrary Execution**: Terraform plans are parsed as passive data structures (AST/JSON); no uploaded code or shell commands are executed.
- **Credential Protection**: AWS Access Keys and database secrets are never echoed in logs, API responses, or generated passports.
- **Cryptographic Evidence Verification**: Cloud Consequence Passports include SHA-256 digests and HMAC signatures to prevent retroactive tampering.

---

## 2. Threat Modeling Matrix (STRIDE)

| Threat | Impact | ATLAS Defense Strategy |
|---|---|---|
| **Spoofing** | Attacker impersonates authorized reviewer | JWT HS256 tokens with short expirations; strict secret key enforcement. |
| **Tampering** | Modifying change assessment after approval | Passport content hash is signed; any change invalidates the SHA-256 seal. |
| **Repudiation** | Engineer denies authorizing risky deletion | Immutable `audit_events` ledger recording user UUID, IP, and timestamp. |
| **Information Disclosure** | Secret leakage in Terraform plan | Sensitive attributes sanitized and masked (`(sensitive)`) during plan parsing. |
| **Denial of Service** | Oversized Terraform plan exhaustion | Strict 10MB upload payload limits and SlowAPI rate limiting per endpoint. |
| **Elevation of Privilege** | Engineer bypassing approval gate | Dual-reviewer requirement enforced on any plan with risk score &gt; 60. |
