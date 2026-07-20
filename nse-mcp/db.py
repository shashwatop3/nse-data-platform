import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

BLOCKED_KEYWORDS = ["insert", "update", "delete", "drop", "truncate", "alter", "create", "grant", "revoke"]

def execute_readonly_sql(sql: str, max_rows: int = 500) -> str:
    sql_lower = sql.lower().strip()
    for kw in BLOCKED_KEYWORDS:
        # Check as whole word to avoid false positives (e.g. "created_at")
        import re
        if re.search(rf"\b{kw}\b", sql_lower):
            return f"Error: '{kw.upper()}' statements are not allowed. Only SELECT queries are permitted."

    if not sql_lower.startswith("select") and not sql_lower.startswith("with"):
        return "Error: Query must start with SELECT or WITH."

    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        return "Error: DATABASE_URL environment variable not set."

    try:
        conn = psycopg2.connect(db_url)
        try:
            cur = conn.cursor()
            cur.execute("SET statement_timeout = '15s';")
            cur.execute(sql)
            rows = cur.fetchmany(max_rows)
            cols = [desc[0] for desc in cur.description]

            if not rows:
                return "No results found."

            # Build a readable markdown-style table
            col_widths = [max(len(str(col)), max((len(str(row[i])) for row in rows), default=0)) for i, col in enumerate(cols)]
            header = " | ".join(str(col).ljust(col_widths[i]) for i, col in enumerate(cols))
            separator = "-+-".join("-" * w for w in col_widths)
            data_rows = [" | ".join(str(v if v is not None else "").ljust(col_widths[i]) for i, v in enumerate(row)) for row in rows]

            result = f"{header}\n{separator}\n" + "\n".join(data_rows)
            if len(rows) == max_rows:
                result += f"\n\n(Showing first {max_rows} rows — use LIMIT/OFFSET to paginate)"
            return result
        finally:
            conn.close()
    except psycopg2.OperationalError as e:
        return f"Database connection error: {e}"
    except psycopg2.Error as e:
        return f"Query error: {e}"
