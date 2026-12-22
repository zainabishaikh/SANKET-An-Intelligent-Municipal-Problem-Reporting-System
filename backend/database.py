"""
Phase 1: SQLite3 Database Connection & Schema Initialization for SANKET.

Creates and manages 4 core tables inside sanket.db:
1. users
2. complaints
3. notifications
4. problemchain_alerts
"""

import os
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_FILE = os.path.join(BASE_DIR, "sanket.db")

TABLE_NAMES = [
    "users",
    "complaints",
    "notifications",
    "problemchain_alerts",
    "complaint_similarities",
    "complaint_history",
]

COMPLAINT_LIFECYCLE_STAGES = [
    "Submitted",
    "Analyzed",
    "Routed",
    "Assigned",
    "Seen",
    "Under Review",
    "Work in Progress",
    "Resolved",
    "Closed",
]

OFFICER_UPDATABLE_STAGES = [
    "Seen",
    "Under Review",
    "Work in Progress",
    "Resolved",
    "Closed",
]


def get_db_connection() -> sqlite3.Connection:
    """Open a SQLite3 connection configured with dict-like Row access."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the 4 relational tables if missing and seed default starter accounts."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. USERS Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        phone TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'Citizen',
        department TEXT DEFAULT 'All',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 2. COMPLAINTS Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS complaints (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ticket_number TEXT UNIQUE NOT NULL,
        citizen_name TEXT NOT NULL,
        citizen_email TEXT NOT NULL,
        citizen_phone TEXT NOT NULL,
        raw_text TEXT NOT NULL,
        formal_draft TEXT NOT NULL,
        category TEXT NOT NULL,
        severity TEXT NOT NULL DEFAULT 'Medium',
        ward TEXT NOT NULL,
        landmark TEXT NOT NULL,
        gps_lat REAL DEFAULT 0.0,
        gps_lng REAL DEFAULT 0.0,
        photo_url TEXT DEFAULT '',
        department TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Submitted',
        seen_at TIMESTAMP,
        assigned_worker TEXT DEFAULT '',
        worker_phone TEXT DEFAULT '',
        officer_remarks TEXT DEFAULT '',
        sla_escalation TEXT DEFAULT 'Normal',
        cluster_id TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 3. NOTIFICATIONS Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_email TEXT NOT NULL,
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        complaint_id INTEGER,
        type TEXT DEFAULT 'status_update',
        is_read INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 4. PROBLEMCHAIN ALERTS Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS problemchain_alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ward TEXT NOT NULL,
        primary_category TEXT NOT NULL,
        secondary_category TEXT NOT NULL,
        root_cause_title TEXT NOT NULL,
        explanation TEXT NOT NULL,
        recommended_action TEXT NOT NULL,
        related_tickets TEXT NOT NULL,
        severity TEXT DEFAULT 'High',
        status TEXT DEFAULT 'Open',
        investigation_notes TEXT DEFAULT '',
        confidence TEXT DEFAULT 'Possible',
        flow_chain TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Safe column migration for existing problemchain_alerts rows
    cursor.execute("PRAGMA table_info(problemchain_alerts)")
    existing_pc_cols = {row["name"] for row in cursor.fetchall()}
    migrations = {
        "status": "TEXT DEFAULT 'Open'",
        "investigation_notes": "TEXT DEFAULT ''",
        "confidence": "TEXT DEFAULT 'Possible'",
        "flow_chain": "TEXT DEFAULT ''",
        "updated_at": "TIMESTAMP",
    }
    for col_name, col_def in migrations.items():
        if col_name not in existing_pc_cols:
            cursor.execute(f"ALTER TABLE problemchain_alerts ADD COLUMN {col_name} {col_def}")

    # 5. SIMILAR COMPLAINTS RELATIONAL LINKS Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS complaint_similarities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_complaint_id INTEGER NOT NULL,
        related_complaint_id INTEGER NOT NULL,
        similarity_score REAL NOT NULL,
        distance_km REAL,
        match_reason TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(source_complaint_id, related_complaint_id)
    )
    """)

    # Safe column migrations for complaints lifecycle & SEEN accountability
    cursor.execute("PRAGMA table_info(complaints)")
    existing_comp_cols = {row["name"] for row in cursor.fetchall()}
    complaint_migrations = {
        "seen_by_officer_id": "INTEGER",
        "seen_by_officer_name": "TEXT DEFAULT ''",
        "seen_by_department": "TEXT DEFAULT ''",
        "analyzed_at": "TIMESTAMP",
        "routed_at": "TIMESTAMP",
        "assigned_at": "TIMESTAMP",
        "under_review_at": "TIMESTAMP",
        "work_started_at": "TIMESTAMP",
        "resolved_at": "TIMESTAMP",
        "closed_at": "TIMESTAMP",
        "resolution_notes": "TEXT DEFAULT ''",
        "resolution_photo_url": "TEXT DEFAULT ''",
        "last_updated_by_id": "INTEGER",
        "last_updated_by_name": "TEXT DEFAULT ''",
    }
    for col_name, col_def in complaint_migrations.items():
        if col_name not in existing_comp_cols:
            cursor.execute(f"ALTER TABLE complaints ADD COLUMN {col_name} {col_def}")

    # Backfill initial pipeline timestamps cleanly on legacy rows without touching seen_at
    cursor.execute("""
        UPDATE complaints
        SET analyzed_at = COALESCE(analyzed_at, created_at),
            routed_at = COALESCE(routed_at, created_at),
            assigned_at = COALESCE(assigned_at, created_at)
    """)

    # 6. COMPLAINT LIFECYCLE AUDIT HISTORY Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS complaint_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        complaint_id INTEGER NOT NULL,
        event_type TEXT NOT NULL,
        stage_name TEXT NOT NULL,
        actor_id INTEGER,
        actor_name TEXT DEFAULT '',
        actor_role TEXT DEFAULT '',
        department TEXT DEFAULT '',
        notes TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Seed starter accounts only when users table is empty
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        default_users = [
            ("citizen", "Rahul Sharma", "citizen@sanket.gov.in", "123456", "9876543210", "Citizen", "None"),
            ("officer_road", "Eng. Vikram Verma", "officer.road@sanket.gov.in", "123456", "9811122233", "Officer", "Road Maintenance"),
            ("officer_water", "Eng. Ananya Iyer", "officer.water@sanket.gov.in", "123456", "9822233344", "Officer", "Water Supply"),
            ("officer_drainage", "Eng. Rajesh Kulkarni", "officer.drainage@sanket.gov.in", "123456", "9833344455", "Officer", "Drainage"),
            ("officer_waste", "Officer Meena Joshi", "officer.waste@sanket.gov.in", "123456", "9844455566", "Officer", "Waste Management"),
            ("officer_electrical", "Eng. Suresh Nair", "officer.electrical@sanket.gov.in", "123456", "9855566677", "Officer", "Electrical"),
            ("commissioner", "Dr. Alok Sen (Municipal Commissioner)", "commissioner@sanket.gov.in", "123456", "9899999999", "Officer", "All"),
        ]
        cursor.executemany("""
        INSERT INTO users (username, name, email, password, phone, role, department)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, default_users)

    conn.commit()
    conn.close()


def get_table_summary() -> List[Dict[str, object]]:
    """Return table names, column lists, and row counts for verification."""
    conn = get_db_connection()
    cursor = conn.cursor()
    summary = []
    for table in TABLE_NAMES:
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        count = cursor.fetchone()[0]
        cursor.execute(f"PRAGMA table_info({table})")
        columns = [row["name"] for row in cursor.fetchall()]
        summary.append({"table": table, "rows": count, "columns": columns})
    conn.close()
    return summary


def get_user_by_contact(identifier: str) -> Optional[Dict[str, Any]]:
    """Find a user row matching a registered email address or 10-digit phone number."""
    cleaned = identifier.strip()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM users WHERE LOWER(email) = LOWER(?) OR phone = ?",
        (cleaned, cleaned),
    )
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def authenticate_user(identifier: str, username: str = "", password: str = "") -> Optional[Dict[str, Any]]:
    """Verify email/mobile number (plus optional username) and password against SQLite3 users."""
    cleaned_ident = identifier.strip()
    cleaned_user = (username or "").strip()
    conn = get_db_connection()
    cursor = conn.cursor()
    if cleaned_user:
        cursor.execute(
            """
            SELECT * FROM users
            WHERE (LOWER(email) = LOWER(?) OR phone = ?)
              AND LOWER(username) = LOWER(?)
            """,
            (cleaned_ident, cleaned_ident, cleaned_user),
        )
    else:
        cursor.execute(
            """
            SELECT * FROM users
            WHERE LOWER(email) = LOWER(?) OR phone = ?
            """,
            (cleaned_ident, cleaned_ident),
        )
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    user = dict(row)
    if user["password"] != password:
        return None
    user.pop("password", None)
    return user


def update_user_password(user_id: int, new_password: str) -> bool:
    """Update a user's password in the SQLite3 users table."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET password = ? WHERE id = ?", (new_password, user_id))
    updated = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return updated


def find_registration_conflict(username: str, email: str, phone: str) -> Optional[str]:
    """Return a clear conflict reason if username, email, or phone is already registered."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT username, email, phone FROM users
        WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?) OR phone = ?
        """,
        (username.strip(), email.strip(), phone.strip()),
    )
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    if row["username"].lower() == username.strip().lower():
        return "This username is already taken. Please choose another."
    if row["email"].lower() == email.strip().lower():
        return "An account with this email address already exists."
    return "An account with this mobile number already exists."


def create_user(
    username: str,
    name: str,
    email: str,
    password: str,
    phone: str,
    role: str = "Citizen",
    department: str = "None",
) -> Dict[str, Any]:
    """Insert a newly verified user into the SQLite3 users table and return safe fields."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO users (username, name, email, password, phone, role, department)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            username.strip(),
            name.strip(),
            email.strip().lower(),
            password,
            phone.strip(),
            role,
            department,
        ),
    )
    user_id = cursor.lastrowid
    conn.commit()
    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    user = dict(row)
    user.pop("password", None)
    return user


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    """Fetch a sanitized user row by primary key for backend session verification."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    user = dict(row)
    user.pop("password", None)
    return user


DEPARTMENT_ALIASES = {
    "Road Maintenance": ["Road Maintenance", "Roads and Infrastructure"],
    "Roads and Infrastructure": ["Roads and Infrastructure", "Road Maintenance"],
    "Water Supply": ["Water Supply"],
    "Drainage": ["Drainage", "Drainage and Sewerage"],
    "Drainage and Sewerage": ["Drainage and Sewerage", "Drainage"],
    "Waste Management": ["Waste Management", "Sanitation and Solid Waste Management"],
    "Sanitation and Solid Waste Management": ["Sanitation and Solid Waste Management", "Waste Management"],
    "Electrical": ["Electrical", "Street Lighting and Electrical Maintenance"],
    "Street Lighting and Electrical Maintenance": ["Street Lighting and Electrical Maintenance", "Electrical"],
    "Other Municipal Services": ["Other Municipal Services"],
}


def get_complaints_for_department(department: str) -> List[Dict[str, Any]]:
    """Return complaints filtered by an officer's department (or all if Commissioner)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    if not department or department == "All":
        cursor.execute("SELECT * FROM complaints ORDER BY id DESC")
    else:
        aliases = DEPARTMENT_ALIASES.get(department, [department])
        clauses = " OR ".join(["department LIKE ?" for _ in aliases])
        params = [f"%{a}%" for a in aliases]
        cursor.execute(f"SELECT * FROM complaints WHERE {clauses} ORDER BY id DESC", params)
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def find_recent_duplicate_complaint(
    citizen_email: str,
    raw_text: str,
    ward: str,
    window_minutes: int = 5,
) -> Optional[Dict[str, Any]]:
    """Prevent duplicate complaint submission for identical text & ward within window_minutes."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT * FROM complaints
        WHERE LOWER(citizen_email) = LOWER(?)
          AND LOWER(TRIM(raw_text)) = LOWER(TRIM(?))
          AND LOWER(TRIM(ward)) = LOWER(TRIM(?))
          AND datetime(created_at) >= datetime('now', ?)
        ORDER BY id DESC LIMIT 1
        """,
        (citizen_email.strip(), raw_text.strip(), ward.strip(), f"-{window_minutes} minutes"),
    )
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def insert_complaint(
    citizen_name: str,
    citizen_email: str,
    citizen_phone: str,
    raw_text: str,
    formal_draft: str,
    category: str,
    severity: str,
    ward: str,
    landmark: str,
    gps_lat: float,
    gps_lng: float,
    photo_url: str,
    department: str,
    cluster_id: str = "",
) -> Dict[str, Any]:
    """Persist a validated complaint and trigger initial citizen registration notification."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM complaints")
    next_seq = int(cursor.fetchone()[0])
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    year = datetime.now().year
    ticket_number = f"SNK-{year}-{next_seq:04d}"

    cursor.execute(
        """
        INSERT INTO complaints (
            ticket_number, citizen_name, citizen_email, citizen_phone,
            raw_text, formal_draft, category, severity, ward, landmark,
            gps_lat, gps_lng, photo_url, department, status, cluster_id,
            analyzed_at, routed_at, assigned_at, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Submitted', ?, ?, ?, ?, ?, ?)
        """,
        (
            ticket_number,
            citizen_name.strip(),
            citizen_email.strip().lower(),
            citizen_phone.strip(),
            raw_text.strip(),
            formal_draft.strip(),
            category,
            severity,
            ward.strip(),
            landmark.strip(),
            float(gps_lat),
            float(gps_lng),
            photo_url.strip(),
            department,
            cluster_id,
            now_str,
            now_str,
            now_str,
            now_str,
            now_str,
        ),
    )
    complaint_id = cursor.lastrowid

    history_seed = [
        (complaint_id, "stage_change", "Submitted", None, citizen_name.strip(), "Citizen", department,
         "Complaint registered by citizen via SANKET portal.", now_str),
        (complaint_id, "stage_change", "Analyzed", None, "SANKET NLP Engine", "System", department,
         f"Rule-based NLP detected {category} ({severity} severity).", now_str),
        (complaint_id, "stage_change", "Routed", None, "SANKET Router", "System", department,
         f"Automated jurisdiction routing assigned ticket to {department}.", now_str),
        (complaint_id, "stage_change", "Assigned", None, "SANKET Router", "System", department,
         f"Queued in {department} ward portal for officer review ({ward.strip()}).", now_str),
    ]
    cursor.executemany(
        """
        INSERT INTO complaint_history (
            complaint_id, event_type, stage_name, actor_id, actor_name,
            actor_role, department, notes, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        history_seed,
    )

    cursor.execute(
        """
        INSERT INTO notifications (user_email, title, message, complaint_id, type)
        VALUES (?, ?, ?, ?, 'status_update')
        """,
        (
            citizen_email.strip().lower(),
            f"Complaint Registered: {ticket_number}",
            f"Your complaint has been registered and automatically routed to {department} for {ward}.",
            complaint_id,
        ),
    )

    conn.commit()
    cursor.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row)


def get_citizen_dashboard_summary(citizen_email: str) -> Dict[str, int]:
    """Compute live complaint counts and unread notifications for an authenticated citizen."""
    clean_email = citizen_email.strip().lower()
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN status IN ('Resolved', 'Closed') THEN 1 ELSE 0 END) AS resolved,
            SUM(CASE WHEN status NOT IN ('Resolved', 'Closed') THEN 1 ELSE 0 END) AS in_progress
        FROM complaints
        WHERE LOWER(citizen_email) = ?
        """,
        (clean_email,),
    )
    row = cursor.fetchone()

    cursor.execute(
        """
        SELECT COUNT(*) AS unread_alerts
        FROM notifications
        WHERE LOWER(user_email) = ? AND is_read = 0
        """,
        (clean_email,),
    )
    notif_row = cursor.fetchone()
    conn.close()

    total = int(row["total"] or 0) if row else 0
    resolved = int(row["resolved"] or 0) if row else 0
    in_progress = int(row["in_progress"] or 0) if row else 0
    unread_alerts = int(notif_row["unread_alerts"] or 0) if notif_row else 0

    return {
        "total": total,
        "in_progress": in_progress,
        "resolved": resolved,
        "unread_alerts": unread_alerts,
    }


def get_all_complaints() -> List[Dict[str, Any]]:
    """Fetch all complaints ordered newest-first for clustering & ProblemChain inference."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM complaints ORDER BY id DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_complaints_by_tickets(ticket_numbers: List[str]) -> List[Dict[str, Any]]:
    """Fetch complaint records matching a list of ticket numbers safely."""
    clean_tickets = [t.strip() for t in ticket_numbers if t.strip()]
    if not clean_tickets:
        return []
    placeholders = ", ".join(["?"] * len(clean_tickets))
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        f"SELECT * FROM complaints WHERE ticket_number IN ({placeholders}) ORDER BY id ASC",
        clean_tickets,
    )
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def save_complaint_similarity_links(source_id: int, matches: List[Dict[str, Any]]) -> None:
    """Persist similar complaint links cleanly without creating duplicate rows."""
    if not matches:
        return
    conn = get_db_connection()
    cursor = conn.cursor()
    for m in matches:
        rel_id = int(m["id"])
        if rel_id == source_id:
            continue
        low_id, high_id = min(source_id, rel_id), max(source_id, rel_id)
        cursor.execute(
            """
            INSERT INTO complaint_similarities (
                source_complaint_id, related_complaint_id, similarity_score, distance_km, match_reason
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(source_complaint_id, related_complaint_id)
            DO UPDATE SET
                similarity_score = excluded.similarity_score,
                distance_km = excluded.distance_km,
                match_reason = excluded.match_reason
            """,
            (
                low_id,
                high_id,
                float(m.get("similarity_score", 0.0)),
                m.get("distance_km"),
                m.get("match_reason", ""),
            ),
        )
    conn.commit()
    conn.close()


def save_or_update_problemchain_alert(
    ward: str,
    primary_category: str,
    secondary_category: str,
    root_cause_title: str,
    explanation: str,
    recommended_action: str,
    related_tickets: str,
    severity: str = "High",
    confidence: str = "Possible",
    flow_chain: str = "",
) -> Dict[str, Any]:
    """Insert a new ProblemChain alert or update its linked tickets without duplicating."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT * FROM problemchain_alerts
        WHERE LOWER(TRIM(ward)) = LOWER(TRIM(?))
          AND root_cause_title = ?
        """,
        (ward, root_cause_title),
    )
    existing = cursor.fetchone()
    if existing:
        existing_dict = dict(existing)
        merged_tickets = sorted(
            {
                t.strip()
                for t in (existing_dict["related_tickets"] + "," + related_tickets).split(",")
                if t.strip()
            }
        )
        merged_str = ", ".join(merged_tickets)
        cursor.execute(
            """
            UPDATE problemchain_alerts
            SET related_tickets = ?, explanation = ?, confidence = ?, flow_chain = ?, updated_at = ?
            WHERE id = ?
            """,
            (merged_str, explanation, confidence, flow_chain, now_str, existing_dict["id"]),
        )
        conn.commit()
        cursor.execute("SELECT * FROM problemchain_alerts WHERE id = ?", (existing_dict["id"],))
        updated = dict(cursor.fetchone())
        conn.close()
        return updated

    cursor.execute(
        """
        INSERT INTO problemchain_alerts (
            ward, primary_category, secondary_category, root_cause_title,
            explanation, recommended_action, related_tickets, severity,
            status, investigation_notes, confidence, flow_chain, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Open', '', ?, ?, ?)
        """,
        (
            ward.strip(),
            primary_category,
            secondary_category,
            root_cause_title,
            explanation,
            recommended_action,
            related_tickets,
            severity,
            confidence,
            flow_chain,
            now_str,
        ),
    )
    alert_id = cursor.lastrowid
    conn.commit()
    cursor.execute("SELECT * FROM problemchain_alerts WHERE id = ?", (alert_id,))
    row = dict(cursor.fetchone())
    conn.close()
    return row


def get_problemchain_alerts(department: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return ProblemChain alerts, filtered by department involvement for Ward Officers."""
    conn = get_db_connection()
    cursor = conn.cursor()
    if not department or department == "All":
        cursor.execute("SELECT * FROM problemchain_alerts ORDER BY id DESC")
    else:
        aliases = DEPARTMENT_ALIASES.get(department, [department])
        clauses = []
        params: List[str] = []
        for alias in aliases:
            clauses.append("primary_category LIKE ? OR secondary_category LIKE ? OR explanation LIKE ?")
            params.extend([f"%{alias}%", f"%{alias}%", f"%{alias}%"])
        where_sql = " OR ".join(clauses)
        cursor.execute(f"SELECT * FROM problemchain_alerts WHERE {where_sql} ORDER BY id DESC", params)
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_problemchain_alert_by_id(alert_id: int) -> Optional[Dict[str, Any]]:
    """Fetch a single ProblemChain alert by primary key."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM problemchain_alerts WHERE id = ?", (alert_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def update_problemchain_investigation(
    alert_id: int,
    status: str,
    investigation_notes: str,
) -> Optional[Dict[str, Any]]:
    """Update a ProblemChain alert's investigation status and officer notes."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE problemchain_alerts
        SET status = ?, investigation_notes = ?, updated_at = ?
        WHERE id = ?
        """,
        (status, investigation_notes.strip(), now_str, alert_id),
    )
    if cursor.rowcount == 0:
        conn.close()
        return None
    conn.commit()
    cursor.execute("SELECT * FROM problemchain_alerts WHERE id = ?", (alert_id,))
    row = dict(cursor.fetchone())
    conn.close()
    return row


def _sla_hours_for_severity(severity: str) -> int:
    sev = (severity or "").strip().lower()
    if sev == "critical":
        return 24
    if sev == "high":
        return 48
    return 72


def compute_complaint_sla_status(complaint: Dict[str, Any]) -> Dict[str, Any]:
    """Evaluate SLA compliance & delay warnings using SANKET 24h/48h/72h windows."""
    sla_hours = _sla_hours_for_severity(complaint.get("severity", "Medium"))
    status = complaint.get("status", "Submitted")
    created_str = complaint.get("created_at") or ""
    elapsed_hours = 0.0
    try:
        created_dt = datetime.strptime(str(created_str)[:19], "%Y-%m-%d %H:%M:%S")
        elapsed_hours = max(0.0, (datetime.now() - created_dt).total_seconds() / 3600.0)
    except Exception:
        elapsed_hours = 0.0

    is_open = status not in ("Resolved", "Closed")
    is_delayed = bool(is_open and elapsed_hours > sla_hours)
    unviewed_24h = bool(is_open and not complaint.get("seen_at") and elapsed_hours >= 24.0)

    delay_reason = ""
    if is_delayed:
        delay_reason = f"SLA Delayed: {elapsed_hours:.1f}h elapsed (target {sla_hours}h for {complaint.get('severity', 'Medium')} severity)."
    elif unviewed_24h:
        delay_reason = f"24h Officer View Reminder: Unseen for {elapsed_hours:.1f}h."

    return {
        "sla_hours": sla_hours,
        "elapsed_hours": round(elapsed_hours, 1),
        "is_delayed": is_delayed,
        "unviewed_24h": unviewed_24h,
        "delay_reason": delay_reason,
    }


def get_complaint_by_id(complaint_id: int) -> Optional[Dict[str, Any]]:
    """Fetch a single complaint record by integer primary key."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_complaint_by_ticket(ticket_number: str) -> Optional[Dict[str, Any]]:
    """Fetch a single complaint record by ticket_number (e.g., SNK-2026-0001)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM complaints WHERE UPPER(TRIM(ticket_number)) = UPPER(TRIM(?))",
        (ticket_number,),
    )
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_complaint_history(complaint_id: int) -> List[Dict[str, Any]]:
    """Return ordered audit trail entries for a complaint."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM complaint_history WHERE complaint_id = ? ORDER BY id ASC",
        (complaint_id,),
    )
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def build_nine_stage_timeline(
    complaint: Dict[str, Any],
    history_rows: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Construct the exact 9-stage SANKET lifecycle with timestamps and explanations."""
    if history_rows is None:
        history_rows = get_complaint_history(int(complaint["id"]))

    history_by_stage: Dict[str, Dict[str, Any]] = {}
    for entry in history_rows:
        if entry.get("event_type") == "stage_change":
            st = entry.get("stage_name", "")
            if st not in history_by_stage:
                history_by_stage[st] = entry

    status = complaint.get("status", "Submitted")
    if status in ("Submitted", "Analyzed", "Routed", "Assigned") and not complaint.get("seen_at"):
        active_idx = 3  # Assigned to department queue; awaiting Officer SEEN
    elif status in COMPLAINT_LIFECYCLE_STAGES:
        active_idx = COMPLAINT_LIFECYCLE_STAGES.index(status)
    else:
        active_idx = 0

    all_closed = status == "Closed"
    sla_info = compute_complaint_sla_status(complaint)

    worker_name = (complaint.get("assigned_worker") or "").strip()
    seen_name = (complaint.get("seen_by_officer_name") or "").strip()
    seen_dept = (complaint.get("seen_by_department") or "").strip()
    dept = complaint.get("department", "Municipal Department")

    stage_timestamps = {
        "Submitted": complaint.get("created_at") or "",
        "Analyzed": complaint.get("analyzed_at") or complaint.get("created_at") or "",
        "Routed": complaint.get("routed_at") or complaint.get("created_at") or "",
        "Assigned": complaint.get("assigned_at") or complaint.get("created_at") or "",
        "Seen": complaint.get("seen_at") or "",
        "Under Review": complaint.get("under_review_at") or "",
        "Work in Progress": complaint.get("work_started_at") or "",
        "Resolved": complaint.get("resolved_at") or "",
        "Closed": complaint.get("closed_at") or "",
    }

    explanations = {
        "Submitted": "Complaint registered by citizen with photo evidence and verified location.",
        "Analyzed": f"Rule-based NLP classified issue as {complaint.get('category', '-')} ({complaint.get('severity', 'Medium')} severity).",
        "Routed": f"Automated jurisdiction routing assigned complaint to {dept}.",
        "Assigned": (
            f"Field worker {worker_name} assigned under {dept}."
            if worker_name
            else f"Queued in {dept} portal for Ward Officer inspection."
        ),
        "Seen": (
            f"Opened and marked SEEN by {seen_name or 'Ward Officer'} ({seen_dept or dept})."
            if complaint.get("seen_at")
            else "Waiting for an authorized Ward Officer to open this complaint."
        ),
        "Under Review": (
            (complaint.get("officer_remarks") or "").strip()
            or "Officer is reviewing complaint details, site photo, and repair scope."
        ),
        "Work in Progress": (
            f"Field team ({worker_name}) actively working on resolution."
            if worker_name
            else "Municipal repair team dispatched and work is underway."
        ),
        "Resolved": (
            (complaint.get("resolution_notes") or "").strip()
            or "Issue resolved by the municipal field team."
        ),
        "Closed": "Resolution verified and complaint officially closed.",
    }

    timeline: List[Dict[str, Any]] = []
    for idx, stage in enumerate(COMPLAINT_LIFECYCLE_STAGES):
        hist = history_by_stage.get(stage)
        ts = stage_timestamps.get(stage) or (hist.get("created_at") if hist else "") or ""

        if all_closed:
            state = "completed"
        elif idx < active_idx:
            state = "completed"
        elif idx == active_idx:
            state = "delayed" if sla_info["is_delayed"] else "current"
        else:
            state = "pending"

        # Pending stages never display fabricated timestamps
        display_ts = ts if state != "pending" else ""
        stage_note = explanations[stage]
        if state == "pending" and idx >= 5:
            stage_note = f"Pending — awaiting completion of {COMPLAINT_LIFECYCLE_STAGES[idx - 1]}."

        timeline.append({
            "step": idx + 1,
            "stage": stage,
            "state": state,
            "timestamp": display_ts,
            "explanation": stage_note,
            "actor": (hist.get("actor_name") if (hist and state != "pending") else "") or "",
        })

    return timeline


def get_citizen_complaints(citizen_email: str, search_query: str = "") -> List[Dict[str, Any]]:
    """Return complaints owned strictly by citizen_email, newest first, with 9-stage tracker."""
    clean_email = citizen_email.strip().lower()
    clean_query = search_query.strip()
    conn = get_db_connection()
    cursor = conn.cursor()
    if clean_query:
        cursor.execute(
            """
            SELECT * FROM complaints
            WHERE LOWER(citizen_email) = ?
              AND UPPER(ticket_number) LIKE UPPER(?)
            ORDER BY id DESC
            """,
            (clean_email, f"%{clean_query}%"),
        )
    else:
        cursor.execute(
            """
            SELECT * FROM complaints
            WHERE LOWER(citizen_email) = ?
            ORDER BY id DESC
            """,
            (clean_email,),
        )
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()

    enriched: List[Dict[str, Any]] = []
    for row in rows:
        hist = get_complaint_history(int(row["id"]))
        row["timeline"] = build_nine_stage_timeline(row, hist)
        row["sla_status"] = compute_complaint_sla_status(row)
        enriched.append(row)
    return enriched


def mark_complaint_seen(complaint_id: int, officer: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Atomically mark a complaint as SEEN on the first authorized officer view.
    Subsequent officer views NEVER reset seen_at; they append an 'officer_view' audit log.
    """
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    officer_id = int(officer["id"])
    officer_name = (officer.get("name") or officer.get("username") or "Ward Officer").strip()
    officer_dept = (officer.get("department") or "Municipal Department").strip()

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,))
    existing_row = cursor.fetchone()
    if not existing_row:
        conn.close()
        return None
    existing = dict(existing_row)

    # Atomic conditional UPDATE guarantees only first viewer marks Seen
    cursor.execute(
        """
        UPDATE complaints
        SET status = CASE
                WHEN status IN ('Submitted', 'Analyzed', 'Routed', 'Assigned') THEN 'Seen'
                ELSE status
            END,
            seen_at = ?,
            seen_by_officer_id = ?,
            seen_by_officer_name = ?,
            seen_by_department = ?,
            assigned_at = COALESCE(assigned_at, created_at),
            last_updated_by_id = ?,
            last_updated_by_name = ?,
            updated_at = ?
        WHERE id = ? AND seen_at IS NULL
        """,
        (
            now_str,
            officer_id,
            officer_name,
            officer_dept,
            officer_id,
            officer_name,
            now_str,
            complaint_id,
        ),
    )
    newly_marked_seen = cursor.rowcount > 0

    if newly_marked_seen:
        cursor.execute(
            """
            INSERT INTO complaint_history (
                complaint_id, event_type, stage_name, actor_id, actor_name,
                actor_role, department, notes, created_at
            )
            VALUES (?, 'stage_change', 'Seen', ?, ?, 'Officer', ?, ?, ?)
            """,
            (
                complaint_id,
                officer_id,
                officer_name,
                officer_dept,
                f"Complaint opened and marked SEEN by {officer_name} ({officer_dept}).",
                now_str,
            ),
        )
        cursor.execute(
            """
            INSERT INTO notifications (user_email, title, message, complaint_id, type)
            VALUES (?, ?, ?, ?, 'seen_alert')
            """,
            (
                existing["citizen_email"].strip().lower(),
                f"Complaint Seen: {existing['ticket_number']}",
                (
                    f"Good news! Your complaint {existing['ticket_number']} was opened and marked SEEN "
                    f"by {officer_name} ({officer_dept}) on {now_str}."
                ),
                complaint_id,
            ),
        )
    else:
        # Subsequent view: record separate audit trail without altering original seen_at
        cursor.execute(
            """
            SELECT id FROM complaint_history
            WHERE complaint_id = ?
              AND event_type = 'officer_view'
              AND actor_id = ?
              AND datetime(created_at) >= datetime(?, '-1 minute')
            LIMIT 1
            """,
            (complaint_id, officer_id, now_str),
        )
        recent_view = cursor.fetchone()
        if not recent_view:
            cursor.execute(
                """
                INSERT INTO complaint_history (
                    complaint_id, event_type, stage_name, actor_id, actor_name,
                    actor_role, department, notes, created_at
                )
                VALUES (?, 'officer_view', ?, ?, ?, 'Officer', ?, ?, ?)
                """,
                (
                    complaint_id,
                    existing.get("status", "Seen"),
                    officer_id,
                    officer_name,
                    officer_dept,
                    f"Viewed again by {officer_name} ({officer_dept}); original SEEN timestamp preserved.",
                    now_str,
                ),
            )

    conn.commit()
    cursor.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,))
    updated = dict(cursor.fetchone())
    conn.close()

    history = get_complaint_history(complaint_id)
    updated["timeline"] = build_nine_stage_timeline(updated, history)
    updated["sla_status"] = compute_complaint_sla_status(updated)
    return {
        "complaint": updated,
        "newly_marked_seen": newly_marked_seen,
        "history": history,
    }


def update_complaint_progress(
    complaint_id: int,
    officer: Dict[str, Any],
    status: str,
    assigned_worker: Optional[str] = None,
    worker_phone: Optional[str] = None,
    officer_remarks: Optional[str] = None,
    resolution_notes: Optional[str] = None,
    work_started_at: Optional[str] = None,
    resolution_photo_url: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Save validated officer progress updates, worker details, resolution evidence,
    and stage timestamps with immutable audit trail entries.
    """
    if status not in OFFICER_UPDATABLE_STAGES:
        raise ValueError(f"Unsupported officer status: {status}")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    officer_id = int(officer["id"])
    officer_name = (officer.get("name") or officer.get("username") or "Ward Officer").strip()
    officer_dept = (officer.get("department") or "Municipal Department").strip()

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,))
    existing_row = cursor.fetchone()
    if not existing_row:
        conn.close()
        return None
    existing = dict(existing_row)

    new_worker = existing.get("assigned_worker", "") if assigned_worker is None else assigned_worker.strip()
    new_worker_phone = existing.get("worker_phone", "") if worker_phone is None else worker_phone.strip()
    new_remarks = existing.get("officer_remarks", "") if officer_remarks is None else officer_remarks.strip()
    new_res_notes = existing.get("resolution_notes", "") if resolution_notes is None else resolution_notes.strip()
    new_res_photo = (
        existing.get("resolution_photo_url", "")
        if resolution_photo_url is None
        else resolution_photo_url.strip()
    )

    # Reject completely redundant duplicate update payloads
    is_exact_duplicate = (
        existing.get("status") == status
        and (existing.get("assigned_worker") or "") == new_worker
        and (existing.get("worker_phone") or "") == new_worker_phone
        and (existing.get("officer_remarks") or "") == new_remarks
        and (existing.get("resolution_notes") or "") == new_res_notes
        and (existing.get("resolution_photo_url") or "") == new_res_photo
    )
    if is_exact_duplicate:
        conn.close()
        history = get_complaint_history(complaint_id)
        existing["timeline"] = build_nine_stage_timeline(existing, history)
        existing["sla_status"] = compute_complaint_sla_status(existing)
        return {"complaint": existing, "history": history, "changed": False}

    # Ensure seen_at is never wiped and populated if missing
    seen_at_val = existing.get("seen_at") or now_str
    seen_by_id_val = existing.get("seen_by_officer_id") or officer_id
    seen_by_name_val = (existing.get("seen_by_officer_name") or "").strip() or officer_name
    seen_by_dept_val = (existing.get("seen_by_department") or "").strip() or officer_dept

    target_idx = COMPLAINT_LIFECYCLE_STAGES.index(status)
    under_review_val = existing.get("under_review_at")
    if target_idx >= COMPLAINT_LIFECYCLE_STAGES.index("Under Review") and not under_review_val:
        under_review_val = now_str

    work_started_val = existing.get("work_started_at")
    if work_started_at and work_started_at.strip():
        work_started_val = work_started_at.strip()[:19].replace("T", " ")
    elif target_idx >= COMPLAINT_LIFECYCLE_STAGES.index("Work in Progress") and not work_started_val:
        work_started_val = now_str

    resolved_val = existing.get("resolved_at")
    if target_idx >= COMPLAINT_LIFECYCLE_STAGES.index("Resolved") and not resolved_val:
        resolved_val = now_str

    closed_val = existing.get("closed_at")
    if target_idx >= COMPLAINT_LIFECYCLE_STAGES.index("Closed") and not closed_val:
        closed_val = now_str

    cursor.execute(
        """
        UPDATE complaints
        SET status = ?,
            seen_at = ?,
            seen_by_officer_id = ?,
            seen_by_officer_name = ?,
            seen_by_department = ?,
            assigned_worker = ?,
            worker_phone = ?,
            officer_remarks = ?,
            resolution_notes = ?,
            resolution_photo_url = ?,
            under_review_at = ?,
            work_started_at = ?,
            resolved_at = ?,
            closed_at = ?,
            last_updated_by_id = ?,
            last_updated_by_name = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (
            status,
            seen_at_val,
            seen_by_id_val,
            seen_by_name_val,
            seen_by_dept_val,
            new_worker,
            new_worker_phone,
            new_remarks,
            new_res_notes,
            new_res_photo,
            under_review_val,
            work_started_val,
            resolved_val,
            closed_val,
            officer_id,
            officer_name,
            now_str,
            complaint_id,
        ),
    )

    change_notes = []
    if existing.get("status") != status:
        change_notes.append(f"Status updated from '{existing.get('status')}' to '{status}'.")
    if new_worker and new_worker != (existing.get("assigned_worker") or ""):
        change_notes.append(f"Assigned field worker: {new_worker}.")
    if new_remarks and new_remarks != (existing.get("officer_remarks") or ""):
        change_notes.append(f"Remarks: {new_remarks}")
    if new_res_notes and new_res_notes != (existing.get("resolution_notes") or ""):
        change_notes.append(f"Resolution notes: {new_res_notes}")
    if new_res_photo and new_res_photo != (existing.get("resolution_photo_url") or ""):
        change_notes.append("Resolution evidence photo uploaded.")

    notes_summary = " ".join(change_notes) or f"Progress updated at stage '{status}'."
    event_type = "stage_change" if existing.get("status") != status else "progress_update"

    cursor.execute(
        """
        INSERT INTO complaint_history (
            complaint_id, event_type, stage_name, actor_id, actor_name,
            actor_role, department, notes, created_at
        )
        VALUES (?, ?, ?, ?, ?, 'Officer', ?, ?, ?)
        """,
        (
            complaint_id,
            event_type,
            status,
            officer_id,
            officer_name,
            officer_dept,
            notes_summary,
            now_str,
        ),
    )

    notif_msg = f"Your complaint {existing['ticket_number']} is now '{status}' ({officer_dept})."
    if new_worker:
        notif_msg += f" Assigned field staff: {new_worker}."
    if new_res_notes and status in ("Resolved", "Closed"):
        notif_msg += f" Resolution: {new_res_notes}"

    cursor.execute(
        """
        INSERT INTO notifications (user_email, title, message, complaint_id, type)
        VALUES (?, ?, ?, ?, 'status_update')
        """,
        (
            existing["citizen_email"].strip().lower(),
            f"Progress Update: {existing['ticket_number']} ({status})",
            notif_msg,
            complaint_id,
        ),
    )

    conn.commit()
    cursor.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,))
    updated = dict(cursor.fetchone())
    conn.close()

    history = get_complaint_history(complaint_id)
    updated["timeline"] = build_nine_stage_timeline(updated, history)
    updated["sla_status"] = compute_complaint_sla_status(updated)
    return {"complaint": updated, "history": history, "changed": True}


def get_citizen_notifications(citizen_email: str) -> List[Dict[str, Any]]:
    """Fetch notifications belonging strictly to citizen_email ordered newest first."""
    clean_email = citizen_email.strip().lower()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT n.*, c.ticket_number
        FROM notifications n
        LEFT JOIN complaints c ON c.id = n.complaint_id
        WHERE LOWER(n.user_email) = ?
        ORDER BY n.id DESC
        """,
        (clean_email,),
    )
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def mark_notifications_read(citizen_email: str, notification_id: Optional[int] = None) -> int:
    """Mark one or all notifications for citizen_email as read."""
    clean_email = citizen_email.strip().lower()
    conn = get_db_connection()
    cursor = conn.cursor()
    if notification_id is not None:
        cursor.execute(
            """
            UPDATE notifications
            SET is_read = 1
            WHERE id = ? AND LOWER(user_email) = ?
            """,
            (notification_id, clean_email),
        )
    else:
        cursor.execute(
            """
            UPDATE notifications
            SET is_read = 1
            WHERE LOWER(user_email) = ? AND is_read = 0
            """,
            (clean_email,),
        )
    updated_count = cursor.rowcount
    conn.commit()
    conn.close()
    return updated_count
