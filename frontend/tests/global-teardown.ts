import { execSync } from 'child_process';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

export default async function globalTeardown() {
  if (process.env.ATLAS_PW_MANAGED === '1') {
    return;
  }
  const rootDir = path.resolve(__dirname, '../..');
  const pythonPath = path.join(rootDir, '.venv', 'Scripts', 'python.exe');
  const teardownScript = path.join(rootDir, 'scripts', 'teardown_e2e_db.py');

  console.log('[Playwright globalTeardown] Cleaning up temporary E2E database...');
  execSync(`"${pythonPath}" "${teardownScript}"`, {
    cwd: rootDir,
    stdio: 'inherit',
    env: {
      ...process.env,
      ATLAS_E2E_MODE: '1',
      ATLAS_TESTING: '1',
    },
  });
}
