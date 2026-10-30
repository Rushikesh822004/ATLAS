# ATLAS — Automated Testing & Verification Strategy

## 1. Testing Pyramid

ATLAS enforces testing across all layers:
1. **Unit Tests**:
   - `test_terraform_parser.py`: Verifies AST transformation, sensitive attribute masking, and action detection.
   - `test_dependency_graph.py`: Verifies NetworkX graph construction, cycle detection, and blast radius calculation.
2. **Integration Tests**:
   - API endpoint status, authentication token generation, and database transaction rollback tests.
3. **Frontend Component & Type Tests**:
   - TypeScript compiler validation (`tsc --noEmit`).
   - Vitest component rendering tests.
4. **CI/CD Quality Gates**:
   - Ruff linting and security scanning.
   - GitHub Actions workflow running on pull requests.

---

## 2. Running Test Suites

### Backend Unit Tests
```powershell
cd d:\ATLAS\backend
pytest -v app/tests/unit
```

### Frontend Typecheck & Build
```powershell
cd d:\ATLAS\frontend
pnpm run typecheck
pnpm run build
```
