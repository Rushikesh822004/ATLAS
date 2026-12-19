import { execSync } from 'child_process';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

export default async function globalSetup() {
  if (process.env.ATLAS_PW_MANAGED === '1') {
    return;
  }
  const rootDir = path.resolve(__dirname, '../..');
  const pythonPath = path.join(rootDir, '.venv', 'Scripts', 'python.exe');
  const setupScript = path.join(rootDir, 'scripts', 'setup_e2e_db.py');

  console.log('[Playwright globalSetup] Initializing dedicated temporary E2E database...');
  execSync(`"${pythonPath}" "${setupScript}"`, {
    cwd: rootDir,
    stdio: 'inherit',
    env: {
      ...process.env,
      DATABASE_URL: 'sqlite+aiosqlite:///data/e2e_test_temp.db',
      DATABASE_SYNC_URL: 'sqlite:///data/e2e_test_temp.db',
      ATLAS_E2E_MODE: '1',
      ATLAS_TESTING: '1',
    },
  });
}
