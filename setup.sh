#!/usr/bin/env bash
set -euo pipefail

KHANA="$(cd "$(dirname "$0")" && pwd)"
echo "Setting up Khana at: $KHANA"

# ── uv ──────────────────────────────────────────────────────────────
if ! command -v uv &>/dev/null; then
  echo "Installing uv..."
  if command -v brew &>/dev/null; then
    brew install uv
  else
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  fi
fi

# ── server/.env ──────────────────────────────────────────────────────
# Shared by the GraphQL server and the Python CLI. Photos still live on local
# disk under data/images; only the database moved to Supabase.
ENV_FILE="$KHANA/server/.env"
mkdir -p "$KHANA/data/images"
if [ ! -f "$ENV_FILE" ]; then
  echo ""
  echo "Khana needs a Supabase Postgres connection string."
  echo "Supabase Dashboard -> your project -> Connect -> ORMs / Prisma"
  echo "(use the session pooler on port 5432)."
  echo ""
  if [ -t 0 ]; then
    read -r -p "DATABASE_URL: " DB_URL
  else
    DB_URL=""
  fi
  if [ -z "$DB_URL" ]; then
    cp "$KHANA/server/.env.example" "$ENV_FILE"
    echo "✗ No connection string given. Wrote a template to $ENV_FILE —"
    echo "  fill in DATABASE_URL and re-run ./setup.sh."
    exit 1
  fi
  printf 'DATABASE_URL="%s"\nPORT=47321\n' "$DB_URL" > "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  echo "Created server/.env"
fi

# ── Python CLI ───────────────────────────────────────────────────────
echo "Installing Python CLI..."
cd "$KHANA/cli" && uv sync

# ── Node server ──────────────────────────────────────────────────────
echo "Installing server dependencies..."
cd "$KHANA/server" && npm install && npx prisma generate && npm run build

# ── Dashboard ────────────────────────────────────────────────────────
echo "Installing dashboard dependencies..."
cd "$KHANA/dashboard" && npm install

# ── Relay types ──────────────────────────────────────────────────────
echo "Generating Relay types..."
cd "$KHANA/dashboard" && npm run relay

# ── Verify DB ────────────────────────────────────────────────────────
# The schema is owned by supabase/migrations. The CLI checks that every table
# and the pantry view exist, and fails with instructions if they don't.
echo "Checking database connection..."
if ! (cd "$KHANA/cli" && KHANA="$KHANA" uv run khana catalog list > /dev/null); then
  echo ""
  echo "✗ Could not reach the Khana schema in Supabase."
  echo "  Apply supabase/migrations/*.sql to your project"
  echo "  (Dashboard -> SQL Editor, or \`supabase db push\`), then re-run ./setup.sh."
  exit 1
fi

# ── Shell profile ────────────────────────────────────────────────────
SHELL_RC=""
if [ -f "$HOME/.zshrc" ]; then
  SHELL_RC="$HOME/.zshrc"
elif [ -f "$HOME/.bashrc" ]; then
  SHELL_RC="$HOME/.bashrc"
elif [ -f "$HOME/.bash_profile" ]; then
  SHELL_RC="$HOME/.bash_profile"
fi

if [ -n "$SHELL_RC" ]; then
  if grep -q 'export KHANA=' "$SHELL_RC"; then
    # Update existing entry
    sed -i '' "s|export KHANA=.*|export KHANA=\"$KHANA\"|" "$SHELL_RC"
  else
    echo "export KHANA=\"$KHANA\"" >> "$SHELL_RC"
  fi
  echo "Added KHANA=$KHANA to $SHELL_RC"
fi

echo ""
echo "✓ Khana is ready."
echo ""
echo "Next: open Claude Code in this directory and say 'start the servers'"
