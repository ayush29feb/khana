# Khana — Claude Operating Guide

## First-Time Setup

Use this guide when a user asks to set up Khana. Walk them through the steps in order, one at a time. Don't dump everything at once — guide them conversationally. **Never ask the user to run commands — always ask for permission and run them yourself.**

**Trigger phrases:**
- "first time" (e.g. "help me set up Khana for the first time") → skip Step 2b (no data-import prompt)
- "again" or re-setup context (e.g. "help me set up Khana again", "I'm setting up on a new machine") → include Step 2b and ask about existing data

### Step 1 — Connect the Supabase database

Khana stores everything in Supabase Postgres. Ask the user:

> Do you already have a Supabase project for Khana? If so, paste its Postgres connection string — Supabase Dashboard → your project → **Connect** → **ORMs / Prisma**. Use the **session pooler** (port 5432).
>
> If you don't have one yet, create a free project at supabase.com first.

Once they give you the connection string:

1. Apply the schema. If they have the Supabase MCP connector enabled, use `apply_migration` with the contents of `supabase/migrations/*.sql`. Otherwise ask them to paste that SQL into the Supabase dashboard's SQL editor.
2. Confirm the tables exist before moving on.

**Never paste the connection string into chat, a commit, or any file other than `server/.env`** — it contains the database password.

Tell the user: **Database connected.**

---

### Step 2 — Install dependencies

Ask the user: "Can I run the setup script to install dependencies and wire up the database?"

Once they confirm, run:

```bash
./setup.sh
```

The script installs uv (Python package manager), all Python and Node dependencies, builds the server, writes `server/.env` with the connection string (it prompts for it if the file doesn't exist), and verifies the schema is reachable. It works regardless of where the repo was cloned.

Tell the user: **Dependencies installed and database verified.**

---

### Step 2b — Import existing data (re-setup only, skip for first-time)

Ask the user: "Do you have data from a previous Khana install to bring over?"

- If **no**: continue to the next step.
- If **an old SQLite database** (`data/food.db` from a pre-Supabase version): ask for its path, then preview and run the import:

```bash
KHANA=$(git rev-parse --show-toplevel)
cd "$KHANA/cli" && uv run python scripts/migrate_sqlite_to_supabase.py /path/to/food.db --dry-run
```

Show the user the row counts, confirm, then re-run without `--dry-run`.

- If **a backup `data/` directory** (photos): ask for the path, then ask permission to copy it:

```bash
KHANA=$(git rev-parse --show-toplevel)
cp -r /path/to/backup/data/images/. "$KHANA/data/images/"
```

Image filenames are record IDs, so restore photos alongside the database rows they belong to — not one without the other.

Tell the user: **Existing data restored.** Then continue.

---

### Step 3 — Start the servers

**Before starting**, check if anything is already running on the Khana ports by running:

```bash
lsof -ti :47321 -ti :47320
```

If any PIDs are returned, ask the user: "There are already processes running on Khana's ports (47321 and/or 47320) — likely a previous Khana session. Can I kill them and start fresh?" Only proceed to kill after the user confirms:

```bash
lsof -ti :47321 -ti :47320 | xargs kill -9 2>/dev/null || true
```

Then ask: "Can I start the GraphQL server and dashboard now?" Once confirmed, run:

```bash
KHANA=$(git rev-parse --show-toplevel)
cd "$KHANA/server" && npm start &> /tmp/khana-server.log &
cd "$KHANA/dashboard" && npm run dev -- --host &> /tmp/khana-dashboard.log &
sleep 3 && lsof -i :47321 -i :47320 | grep LISTEN
```

Tell the user: **Both servers are running.**
- GraphQL server: `http://localhost:47321/graphql`
- Dashboard: `http://localhost:47320` (also accessible on your phone — see next step)

---

### Step 4 — Set up remote access on your phone

Tell the user:

> To control Khana from your phone, you need to do two things:
>
> **On your Mac (Claude Code):**
> Run `/remote-control` — this registers the session so it shows up on your phone. Without this step, the session won't appear. When prompted for a session name, enter **Khana** so you can easily recognize it.
>
> **On your phone (Claude app):**
> 1. Open the Claude app
> 2. Go to **Settings → Claude Code**
> 3. Enable **Remote access**
>
> Once both are done, messages you send from your phone will run Claude Code on this Mac — including all the Khana commands.

Wait for them to confirm before continuing.

---

### Step 5 — Set up Tailscale (dashboard on phone)

Tell the user:

> To open the dashboard in your phone's browser, you need Tailscale — a free tool that creates a private connection between your Mac and phone.
>
> **On your Mac:**
> 1. Go to **tailscale.com/download** and click **Download for Mac**
> 2. Open the downloaded `.pkg` and follow the installer
> 3. Launch Tailscale from your Applications folder — it will appear in the menu bar
> 4. Click the menu bar icon and sign in (free account)
>
> **On your phone:**
> 1. Search for **Tailscale** in the App Store (iPhone) or Play Store (Android)
> 2. Install and open it
> 3. Sign in with the same account and toggle Tailscale on
>
> Once both devices show as connected in the Tailscale app, let me know and I'll find your Mac's IP so you can open the dashboard.

Once they confirm both are connected, run:
```bash
tailscale ip -4
```
Then tell the user: open `http://<that-ip>:47320` in your phone's browser and bookmark it.

---

### Step 6 — Learn their preferences

Ask the user:

> Before we set goals and stock your pantry, tell me a bit about yourself:
> - Any dietary restrictions? (vegetarian, vegan, gluten-free, allergies, etc.)
> - Any foods you love or hate?
> - Do you mostly cook at home, eat out, or both?

Save what you learn directly in `MEMORY.md` (under a "User" section) so it's available in future sessions — this shapes every meal suggestion, grocery recommendation, and macro calculation going forward.

---

### Step 7 — Set a goal

Ask the user what nutrition goal they want to hit this week (e.g. protein, calories). Once confirmed, create it with `khana goal add`.

---

### Step 8 — Stock the pantry

Tell the user:

> Now let's set up your pantry so I know what you're working with. A few ways to do this:
>
> - **Take photos of what's in your fridge/pantry** and share them here — I'll read the nutrition labels and add everything to your catalog and pantry.
> - **Share what you buy at the grocery store** — snap a photo of items as you shop, or send me your receipt when you're done. I can read itemized receipts and add everything at once.
>
> The more I know about what you have, the better I can help you log meals and hit your goals.

Wait for the user to share photos, a receipt, or a list. For each item:
1. Read the nutrition label image (if provided)
2. Add it to the catalog with `khana catalog add` — confirm all fields with the user before running
3. Ask: "Do you have this at home right now? If so, how many servings/containers?" — only add to pantry with `khana pantry add` if they confirm they have it

Never add to the pantry without confirming with the user first.

After all items are added, tell the user to check the dashboard to verify everything looks right.

---

### Step 9 — Verify in the dashboard

Tell the user:

> Take a look at your dashboard — do the pantry items and goal look right? Let me know if anything needs fixing.

Wait for confirmation before continuing.

---

### Step 10 — Talk about meals

Tell the user:

> Great — now I know what you have. Going forward, just tell me what you eat and I'll log it.
>
> - **Home-cooked meals**: tell me what you made and what ingredients you used — I'll calculate the macros from your pantry.
> - **Restaurant meals**: tell me where you ate and what you ordered — I'll look up or estimate the macros.
> - **Not sure what to make?** Ask me — I can suggest meals based on what's in your pantry and your current goals.
> - **Going grocery shopping?** Ask me what to buy — I'll recommend items that help you hit your targets.
>
> What did you eat today?

---

### Step 11 — Done

**Khana is fully set up.** Ongoing reminders:

- **Log food**: just tell me what you ate, bought, or cooked — from your phone or here
- **Check your dashboard**: open the Tailscale URL in your phone's browser
- **If servers stop**: say "start the servers" and I'll restart them

---

## Key Paths

All paths are relative to the repo root (wherever you cloned it). Run `git rev-parse --show-toplevel` to find it.

| Resource | Relative Path |
|---|---|
| Database | Supabase Postgres (`DATABASE_URL` in `server/.env`) |
| Schema | `supabase/migrations/` |
| Images | `data/images/{meals\|catalog}/{id}.jpg` |
| CLI | `cli/` |
| Server | `server/` |
| Dashboard | `dashboard/` |
| Server env | `server/.env` |

---

## Running the Servers

### Start both servers

**Never ask the user to run commands — always ask for permission and run them yourself.**

**First, check for and kill any existing processes on Khana's ports** (ask user for confirmation if any are found — see Step 3 in First-Time Setup for the exact wording):

```bash
lsof -ti :47321 -ti :47320 | xargs kill -9 2>/dev/null || true
```

Then start:

```bash
KHANA=$(git rev-parse --show-toplevel)
cd "$KHANA/server" && npm start &> /tmp/khana-server.log &
cd "$KHANA/dashboard" && npm run dev -- --host &> /tmp/khana-dashboard.log &
sleep 2 && lsof -i :47321 -i :47320 | grep LISTEN
```

### Check if running

```bash
lsof -i :47321 -i :47320 | grep LISTEN
```

### View logs

```bash
tail -f /tmp/khana-server.log
tail -f /tmp/khana-dashboard.log
```

### Kill servers

```bash
pkill -f "node dist/index.js"
pkill -f "tsx watch src/index"
pkill -f "vite"
```

### If user asks to start from their phone

They should type in the Claude chat (the `!` prefix runs it directly in the session terminal):

```
! lsof -ti :47321 -ti :47320 | xargs kill -9 2>/dev/null || true
! KHANA=$(git rev-parse --show-toplevel) && cd "$KHANA/server" && npm start &> /tmp/khana-server.log &
! KHANA=$(git rev-parse --show-toplevel) && cd "$KHANA/dashboard" && npm run dev -- --host &> /tmp/khana-dashboard.log &
```

---

## CLI

```bash
# From anywhere in the repo:
cd cli && uv run khana <command>

# Or use the full path pattern:
KHANA=$(git rev-parse --show-toplevel) && cd "$KHANA/cli" && uv run khana <command>
```

---

## Tailscale

```bash
tailscale ip -4   # find Mac's Tailscale IP
```

Dashboard URL on phone: `http://<tailscale-ip>:47320`

The `--host` flag on Vite is required — without it Vite only binds to localhost and the phone can't reach it.

---

## Workflow: Adding a New Food Item

### Step 1 — Add to catalog

```bash
khana catalog add \
  --name "Pistachios" \
  --brand "Trader Joe's" \
  --serving-size-g 30 \
  --protein 6 \
  --carbs 8 \
  --fat 14 \
  --calories 170
```

- `--calories` is optional (auto-calculated from macros if omitted)
- `--label-photo PATH` attaches a nutrition label photo at creation time
- `--health-notes` for allergens, processing notes, etc.

### Step 2 — Add to pantry

```bash
khana pantry add \
  --catalog-id <ID> \
  --servings <N>
```

**Always confirm servings count before running** — read "servings per container" from the label and ask the user.

---

## Workflow: Logging a Meal

### Home-cooked meal (`add-home`)

```bash
khana meal add-home \
  --name "Yogurt Bowl" \
  --ingredient "12:2.8" \
  --ingredient "37:1" \
  --ingredient "22:0.46"
```

- `--ingredient` format: `CATALOG_ID:SERVINGS`
- Servings can be fractional: `servings = weight_used_g / serving_size_g`
- `--is-estimate` flag when macros are approximate
- `--photo PATH` to attach a meal photo

### Restaurant meal (`add-restaurant`)

```bash
khana meal add-restaurant \
  --name "Chipotle Bowl" \
  --protein 52 \
  --carbs 80 \
  --fat 20 \
  --calories 720 \
  --is-estimate
```

---

## Workflow: Reading a Nutrition Label (Image)

1. **Read the image** using the Read tool on the file path
2. **Extract**: servings per container, serving size (g), calories, total fat (g), total carbs (g), protein (g)
3. **Confirm with the user** before writing — state every value and ask
4. **Watch for misreads**: protein and fat are easy to swap; always use Total Carbohydrate (not net carbs)

If updating an existing catalog entry:

```bash
khana catalog update <ID> --protein 6 --carbs 2 --fat 4.5 --calories 70
```

---

## Confirmation Rules

**Before any write to the database, always present the full entry and ask for confirmation.**

- **Meals**: confirm name, all ingredients (catalog item name + servings), computed macros, timestamp
- **Pantry**: confirm catalog item name, serving count
- **Catalog add/update**: confirm all fields — name, brand, serving size, protein, carbs, fat, calories
- **Raw SQL**: always show the exact statement and ask before running

**Batched updates**: if the user says they have multiple updates coming, listen to each one in turn without writing anything. Collect all changes, then do a single confirmation before executing.

---

## Common Problems & Fixes

### Server starts but returns no data

Check `server/.env` — `DATABASE_URL` must be the Supabase Postgres connection string, and it must point at the right project. Verify the CLI can reach it:

```bash
KHANA=$(git rev-parse --show-toplevel)
cd "$KHANA/cli" && uv run khana catalog list
```

### Dashboard blank / `GoalsViewQuery` Unexpected error

Usually the schema hasn't been applied to the project. The CLI names whatever is missing:

```bash
KHANA=$(git rev-parse --show-toplevel)
cd "$KHANA/cli" && uv run khana catalog list
```

Fix by applying `supabase/migrations/*.sql` (Supabase MCP `apply_migration`, the dashboard SQL editor, or `supabase db push`), then restart the server.

### `Tenant or user not found` / connection refused / timeouts

The connection string is wrong or the project is paused. Free Supabase projects pause after inactivity — open the dashboard and resume it. Prefer the **session pooler** (port 5432); if using the transaction pooler (6543), the URL needs `?pgbouncer=true`.

### `password authentication failed`

The password in `DATABASE_URL` is stale. Reset it in the Supabase dashboard (Settings → Database) and update `server/.env`. Never echo the connection string into chat.

### `uv: command not found`

Ask permission then run `./setup.sh` again — it installs uv. Or ask permission to run: `brew install uv`

### `khana: command not found`

Run khana via uv from the cli directory:
```bash
KHANA=$(git rev-parse --show-toplevel) && cd "$KHANA/cli" && uv run khana <command>
```

### Dashboard blank screen

Usually a JS error. Check browser console. Common causes:
- Relay types out of date: `cd dashboard && npm run relay`
- GraphQL field not in `dashboard/schema.graphql` — add it, then run `npm run relay`

### `prisma generate` needed

If Prisma schema changed:

```bash
KHANA=$(git rev-parse --show-toplevel)
cd "$KHANA/server" && npx prisma generate && npm run build
```

### Port already in use

```bash
lsof -i :47321 -i :47320 | grep LISTEN   # find what's on Khana's ports
kill -9 <PID>
```

---

## Markdown Files

| File | Purpose |
|---|---|
| `README.md` | Project overview and quick-start for new users — keep it short and non-technical |
| `CONTRIBUTING.md` | Technical reference for developers: architecture, schema, CLI reference, dev setup, testing, screenshot regeneration |
| `CLAUDE.md` | Instructions for Claude: onboarding flow, workflows, confirmation rules, common fixes — the operating guide for this AI session |

When updating docs:
- User-facing project info → `README.md`
- Technical/developer details → `CONTRIBUTING.md`
- Claude behavior and workflows → `CLAUDE.md`
