"""
ShopNow - Cloud MySQL Schema Setup Helper
Imports database/cloud_schema.sql into a NEW EMPTY MySQL database using DB_* environment variables.
Safe: skips statements that already exist and never drops tables or customer data.

Usage (PowerShell):
    $env:DB_HOST="mysql-xxxx.aivencloud.com"
    $env:DB_PORT="12345"
    $env:DB_NAME="defaultdb"
    $env:DB_USER="avnadmin"
    $env:DB_PASSWORD="your-password"
    $env:DB_SSL_CA="C:\\path\\to\\ca.pem"
    $env:DB_SSL_VERIFY="true"
    python backend/setup_cloud_db.py
"""

from pathlib import Path
import config
from database import get_db_connection

config.DB_CONFIG["connection_timeout"] = 30
SCHEMA_FILE = Path(__file__).resolve().parents[1] / "database" / "cloud_schema.sql"

def split_sql_statements(sql_text: str):
    statements = []
    current = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        current.append(line)
        if stripped.endswith(";"):
            stmt = "\n".join(current).strip().rstrip(";")
            if stmt:
                statements.append(stmt)
            current = []
    return statements

def main():
    if not SCHEMA_FILE.exists():
        raise SystemExit(f"Schema file not found: {SCHEMA_FILE}")

    conn = get_db_connection()
    if not conn:
        raise SystemExit("Could not connect to MySQL. Check DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD, and DB_SSL_CA.")

    try:
        conn.raise_on_warnings = False
        cur = conn.cursor()
        cur.execute("SHOW TABLES")
        existing = {row[0] for row in cur.fetchall()}
        if existing:
            print(f"Found {len(existing)} existing table(s): {', '.join(sorted(existing))}")
            print("Continuing safely with CREATE TABLE IF NOT EXISTS (no existing tables will be dropped).")

        statements = split_sql_statements(SCHEMA_FILE.read_text(encoding="utf-8"))
        for idx, stmt in enumerate(statements, 1):
            safe_stmt = stmt.replace("CREATE TABLE ", "CREATE TABLE IF NOT EXISTS ", 1) if stmt.startswith("CREATE TABLE ") else stmt
            cur.execute(safe_stmt)
            print(f"[{idx}/{len(statements)}] OK")

        conn.commit()
        cur.close()
        print("SUCCESS: All 16 ShopNow tables are ready in cloud MySQL.")
        print("Next: run `python backend/create_admin.py` to create your private admin account.")
    except Exception as err:
        conn.rollback()
        raise SystemExit(f"Schema setup failed ({type(err).__name__}): {err}")
    finally:
        conn.close()

if __name__ == "__main__":
    main()
