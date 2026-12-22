# Locate Mate — Personal Asset Tracker

A Java & Spring Boot web application to track and manage the physical location of personal documents and assets, backed by MySQL and a clean HTML/CSS/JS frontend.

## Tech Stack
- **Backend:** Java 21, Spring Boot 3.2.5 (Spring Web, Spring Data JPA, Bean Validation)
- **Database:** MySQL (plus optional `h2` profile for standalone quick demo)
- **Frontend:** Responsive HTML5, CSS3, and Vanilla JavaScript consuming REST APIs
- **Build Tool:** Gradle

## Features
- **Hierarchical Physical Locations:** Organize storage spaces (`Home > Master Bedroom > Study Desk > Top Drawer > Blue Document Folder`) with cycle detection and safe delete guards.
- **Asset & Document Inventory (CRUD):** Track documents, electronics, keys, financial & medical items with serial/doc numbers, tags, notes, and estimated value.
- **Immutable Location History:** Every creation, move, check-in/out, loan, return, and missing/found update is logged in `location_history`.
- **Lending & Overdue Tracker:** Record who borrowed an item, expected return date, and overdue alerts.
- **Expiry Reminders:** Highlights documents, policies, and warranties expiring within 60 days or already expired.
- **Dashboard Analytics, Printable Labels & CSV Export:** Summary KPIs, category distribution, printable storage tags, and one-click CSV download.

## Database Setup (MySQL)
`application.properties` connects to MySQL using environment variables (with sensible defaults):
- `DB_HOST` (default: `localhost`)
- `DB_PORT` (default: `3306`)
- `DB_NAME` (default: `locate_mate`)
- `DB_USER` (default: `root`)
- `DB_PASSWORD` (default: empty)

MySQL tables are auto-created/updated via JPA (`spring.jpa.hibernate.ddl-auto=update`) with `createDatabaseIfNotExist=true`, and a reference SQL script is included in `database/schema.sql`.

## Running the Application
Set your MySQL credentials (example in PowerShell):
```powershell
$env:JAVA_HOME="C:\Program Files\Android\Android Studio\jbr"
$env:DB_USER="root"
$env:DB_PASSWORD="your_mysql_password"
gradle bootRun
```

Or run in standalone local H2 demo mode (no MySQL password required):
```powershell
gradle bootRun --args="--spring.profiles.active=h2"
```

Then open: `http://localhost:8080`

## Running Tests
```powershell
gradle test
```

## Key REST API Endpoints
- `GET /api/dashboard/summary` — KPI counts, alerts, category breakdown, recent activity
- `GET/POST/PUT/DELETE /api/locations` — Manage hierarchical storage locations
- `GET/POST/PUT/DELETE /api/assets` — Search, filter, and manage assets
- `POST /api/assets/{id}/move` — Move asset to another physical location
- `POST /api/assets/{id}/lend` & `POST /api/assets/{id}/return` — Track lent items
- `POST /api/assets/{id}/status` — Mark item `STORED`, `IN_USE`, or `MISSING`
- `GET /api/assets/{id}/history` & `GET /api/history` — Movement & status history
- `GET /api/assets/export/csv` — Download inventory as CSV
