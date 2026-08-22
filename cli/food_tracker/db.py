import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session

# Repo root. KHANA still wins so existing shell profiles keep working, but we
# fall back to walking up from this file so the CLI runs without any setup.
REPO_ROOT = Path(os.environ.get("KHANA") or Path(__file__).resolve().parents[2])

# Photos live on disk next to the repo; only their relative path is stored in
# the database, so this is independent of where Postgres lives.
IMAGES_ROOT = str(REPO_ROOT / "data" / "images")

# The server's .env is the single source of truth for the connection string,
# shared by the CLI and the GraphQL server.
ENV_FILE = REPO_ROOT / "server" / ".env"

# Query parameters that Prisma understands but libpq does not. They live in the
# shared DATABASE_URL, so strip them before handing the URL to SQLAlchemy.
_PRISMA_ONLY_PARAMS = {
    "pgbouncer",
    "connection_limit",
    "pool_timeout",
    "schema",
    "socket_timeout",
    "sslaccept",
    "statement_cache_size",
}

PANTRY_VIEW_SQL = """
DROP VIEW IF EXISTS pantry;
CREATE VIEW pantry AS
SELECT
    c.id          AS catalog_id,
    c.name,
    c.brand,
    c.category,
    c.protein_per_serving,
    c.carbs_per_serving,
    c.fat_per_serving,
    c.health_notes,
    SUM(t.delta)                         AS servings_remaining,
    SUM(t.delta) * c.protein_per_serving AS protein_available
FROM pantry_transactions t
JOIN food_catalog c ON c.id = t.catalog_id
GROUP BY c.id, c.name, c.brand, c.category,
         c.protein_per_serving, c.carbs_per_serving, c.fat_per_serving, c.health_notes
HAVING SUM(t.delta) >= 0.05
"""

_REQUIRED_RELATIONS = (
    "food_catalog",
    "meals",
    "pantry_transactions",
    "goals",
    "pantry",
)


def _read_env_file(path: Path) -> dict[str, str]:
    """Minimal KEY=VALUE reader so the CLI can share the server's .env."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


_POSTGRES_SCHEMES = ("postgres", "postgresql", "postgresql+psycopg")


def _rewrite(url: str, scheme: str) -> str:
    """Re-scheme a Postgres URL and drop query params only Prisma understands.

    Non-Postgres URLs (SQLite, in tests) pass through untouched.
    """
    split = urlsplit(url)
    if split.scheme not in _POSTGRES_SCHEMES:
        return url

    params = [(k, v) for k, v in parse_qsl(split.query, keep_blank_values=True)
              if k not in _PRISMA_ONLY_PARAMS]
    return urlunsplit((scheme, split.netloc, split.path,
                       urlencode(params), split.fragment))


def normalize_url(url: str) -> str:
    """Connection URL for SQLAlchemy, with the psycopg (v3) driver selected."""
    return _rewrite(url, "postgresql+psycopg")


def libpq_url(url: str) -> str:
    """Connection URL for a bare psycopg/libpq connect()."""
    return _rewrite(url, "postgresql")


def _resolve_database_url() -> str | None:
    return os.environ.get("DATABASE_URL") or _read_env_file(ENV_FILE).get("DATABASE_URL")


# Module-level so tests can point the CLI at a throwaway database.
DATABASE_URL = _resolve_database_url()


def _verify_schema(engine) -> None:
    """Postgres schema is owned by supabase/migrations, not by create_all().

    One round trip: the CLI runs against a remote database, so this checks every
    relation in a single query rather than one per table.
    """
    with engine.connect() as conn:
        present = {
            row[0] for row in conn.execute(
                text(
                    "SELECT relname FROM pg_class c "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' AND c.relname = ANY(:names)"
                ),
                {"names": list(_REQUIRED_RELATIONS)},
            )
        }
    missing = [name for name in _REQUIRED_RELATIONS if name not in present]
    if missing:
        raise RuntimeError(
            "Database is missing: " + ", ".join(missing) + ". Apply "
            "supabase/migrations/20260822051705_init_khana_schema.sql to your "
            "Supabase project (Dashboard -> SQL Editor, or `supabase db push`)."
        )


def _make_engine(url: str):
    normalized = normalize_url(url)
    is_postgres = normalized.startswith("postgresql")

    connect_args = {}
    if is_postgres:
        # Supabase's transaction-mode pooler cannot hold server-side prepared
        # statements; disabling them keeps both pooler modes working.
        connect_args["prepare_threshold"] = None

    engine = create_engine(
        normalized,
        echo=False,
        pool_pre_ping=is_postgres,
        connect_args=connect_args,
    )

    if is_postgres:
        _verify_schema(engine)
    else:
        from .models import Base

        Base.metadata.create_all(engine)
        with engine.connect() as conn:
            for stmt in PANTRY_VIEW_SQL.split(";"):
                stmt = stmt.strip()
                if stmt:
                    conn.execute(text(stmt))
            conn.commit()
    return engine


_engine = None


def get_engine():
    global _engine
    if _engine is None:
        if not DATABASE_URL:
            raise RuntimeError(
                "DATABASE_URL is not set. Put your Supabase connection string in "
                f"{ENV_FILE} (or export DATABASE_URL). Run ./setup.sh to create it."
            )
        _engine = _make_engine(DATABASE_URL)
    return _engine


SessionLocal = None


@contextmanager
def get_session() -> Iterator[Session]:
    global SessionLocal
    if SessionLocal is None:
        SessionLocal = sessionmaker(bind=get_engine())
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
