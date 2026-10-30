# ATLAS — Developer Setup & Contribution Guide

## 1. Local Environment Prerequisites

Ensure you have the following installed:
- **Python**: 3.11 or higher
- **Node.js**: 20.x or higher with `pnpm`
- **Docker Desktop**: With Linux containers enabled

---

## 2. Backend Local Development

```powershell
cd d:\ATLAS\backend

# 1. Create and activate virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp ..\.env.example .env

# 4. Run database migrations
alembic upgrade head

# 5. Start development server
uvicorn app.main:app --reload --port 8000
```

---

## 3. Frontend Local Development

```powershell
cd d:\ATLAS\frontend

# 1. Install dependencies
pnpm install

# 2. Start Vite development server
pnpm run dev
```

Visit `http://localhost:3000` to interact with the UI.

---

## 4. Running Automated Tests

```powershell
# Run backend unit tests
cd d:\ATLAS\backend
pytest -v app/tests/unit

# Run frontend tests
cd d:\ATLAS\frontend
pnpm run test
```
