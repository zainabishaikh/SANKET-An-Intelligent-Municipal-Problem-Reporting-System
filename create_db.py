"""
Standalone SQLite3 database creator and inspector for SANKET (Phase 1).

Usage:
    python create_db.py          # Create tables if missing & inspect DB
    python create_db.py --reset  # Delete & recreate a clean fresh database
"""

import os
import sys
from backend.database import DB_FILE, init_db, get_table_summary


def main() -> None:
    """Create or reset sanket.db and print table structure."""
    if "--reset" in sys.argv and os.path.exists(DB_FILE):
        os.remove(DB_FILE)
        print("Removed existing sanket.db for a clean reset.")

    init_db()
    print("SQLite3 database initialized successfully.")
    print(f"\nDatabase File : {DB_FILE}")
    print(f"File Exists   : {os.path.exists(DB_FILE)} ({os.path.getsize(DB_FILE)} bytes)\n")

    for info in get_table_summary():
        cols = ", ".join(info["columns"])
        print(f"- {info['table']:<20} | Rows: {info['rows']:<3} | Columns ({len(info['columns'])}): {cols}")


if __name__ == "__main__":
    main()
