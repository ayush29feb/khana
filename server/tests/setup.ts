import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

// These tests run against a real database. The server itself gets DATABASE_URL
// from server/.env via `node --env-file`; vitest does not, so load it here so
// `npm test` works without exporting anything in the shell.
if (!process.env.DATABASE_URL) {
  const envFile = join(dirname(fileURLToPath(import.meta.url)), '..', '.env');
  if (existsSync(envFile)) {
    for (const line of readFileSync(envFile, 'utf8').split('\n')) {
      const match = line.match(/^\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*)\s*$/i);
      if (!match) continue;
      const [, key, rawValue] = match;
      const value = rawValue.replace(/^(['"])(.*)\1$/, '$2');
      process.env[key] ??= value;
    }
  }
}

if (!process.env.DATABASE_URL) {
  throw new Error(
    'DATABASE_URL is not set. These tests query a real Postgres database — ' +
      'put your Supabase connection string in server/.env (see .env.example).'
  );
}
