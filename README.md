# SANKET – Intelligent Municipal Problem Reporting, Smart Routing & ProblemChain Detection System

**SANKET – Your City, Your Voice.**  
A full-stack civic grievance redressal platform powered by a **FastAPI** backend, **SQLite3** relational database, **HTML5/CSS3/Vanilla JS** mobile-responsive web portal, and **Python Flet** cross-platform mobile client.

---

## Project Structure

- `backend/`
  - `main.py` – FastAPI REST API, cookie-based RBAC authentication, and protected page routes
  - `database.py` – SQLite3 schema (`users`, `complaints`, `notifications`, `problemchain_alerts`, `complaint_similarities`, `complaint_history`), SEEN accountability, and 9-stage lifecycle tracker
  - `nlp_engine.py` – Rule-based NLP classification (6 departments), severity scoring, formal petition drafting, geographical clustering, and ProblemChain detection
- `static/` – Public auth pages (`role-select.html`, `login.html`, `officer-login.html`, `register.html`, `access-denied.html`) and uploaded evidence images (`uploads/`)
- `templates/` – Role-protected Citizen & Officer portals (`index.html`, `file-complaint.html`, `file-complaint-step2.html`..`step4.html`, `track.html`, `alerts.html`, `officer-dashboard.html`)
- `app.py` – Python Flet mobile/desktop client (`SanketApiClient`)
- `create_db.py` – Standalone SQLite3 database creator and table inspector
- `test_system.py` – End-to-end automated integration test suite
- `requirements.txt` – Python backend & QR dependencies (`fastapi`, `uvicorn`, `pydantic`, `qrcode`, `pillow`, `requests`)

---

## 1. One-Time Prerequisites & Database Setup (PowerShell)

1. **Open PowerShell** and navigate to the project folder:
   ```powershell
   cd c:\Users\zaina\Desktop\sanket-project
   ```

2. **Install dependencies (if not already installed):**
   ```powershell
   & "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m pip install -r requirements.txt
   & "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m pip install flet
   ```

3. **(Optional) Initialize/verify the SQLite database (`sanket.db`):**
   ```powershell
   & "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" create_db.py
   ```
   *(The backend also initializes missing tables and starter accounts automatically at startup without overwriting existing data.)*

---

## 2. How to Run the Web Application (Backend + Web Frontend)

Because FastAPI serves both the REST API and the HTML/CSS/JS frontend, **one command runs the entire Web App**.

### Option A: Run on This PC (Desktop Browser)

1. Start the FastAPI server:
   ```powershell
   cd c:\Users\zaina\Desktop\sanket-project
   & "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
   ```
2. Open your browser:
   - **Web App:** `http://127.0.0.1:8000`
   - **Swagger API Docs:** `http://127.0.0.1:8000/docs`

### Option B: Run Web App on Your Mobile Phone (via PowerShell QR Code)

1. Connect your **PC and phone to the same Wi-Fi network or mobile hotspot**.
2. Print the QR code for your PC's Wi-Fi IP and start the backend server:
   ```powershell
   cd c:\Users\zaina\Desktop\sanket-project

   & "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -c "import socket, qrcode; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); ip='127.0.0.1'
   try: s.connect(('8.8.8.8', 80)); ip=s.getsockname()[0]
   except Exception: ip=socket.gethostbyname(socket.gethostname())
   finally: s.close()
   url=f'http://{ip}:8000'; print('\nScan this QR on your phone:', url, '\n'); qr=qrcode.QRCode(border=2); qr.add_data(url); qr.print_ascii(invert=True)"

   & "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
   ```
3. **Allow Windows Firewall** access if prompted on port `8000`.
4. Scan the printed QR code with your phone's camera (or open the printed `http://<YOUR_PC_IP>:8000` URL in Chrome/Safari).

---

## 3. How to Run the Python Flet Mobile Application (`app.py`)

Running the Flet mobile app uses **two PowerShell terminals**: Terminal 1 runs the FastAPI backend, and Terminal 2 runs the Flet frontend.

### Step 1: Start the Backend Server (Terminal 1)
```powershell
cd c:\Users\zaina\Desktop\sanket-project
& "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

### Step 2A: Launch Flet Mobile Preview Window on PC (Terminal 2)
```powershell
cd c:\Users\zaina\Desktop\sanket-project
$env:SANKET_API_URL = "http://127.0.0.1:8000"
& "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" app.py
```

### Step 2B: Launch Flet App on Your Android Phone via QR Code (Terminal 2)
1. Ensure your phone and PC are on the **same Wi-Fi / hotspot** and install the **Flet** app from the Google Play Store.
2. Find your PC IPv4 address (e.g., from `ipconfig` or printed in Section 2B above) and set `SANKET_API_URL` before starting Flet:
   ```powershell
   cd c:\Users\zaina\Desktop\sanket-project
   $env:SANKET_API_URL = "http://<YOUR_PC_IP>:8000"
   & "$env:LOCALAPPDATA\Programs\Python\Python311\Scripts\flet.exe" run --android app.py
   ```
   *(Replace `<YOUR_PC_IP>` with your actual IPv4 address, such as `192.168.1.20`.)*
3. Scan the QR code displayed by Flet inside the Android **Flet** app.

---

## 4. Starter Demo Accounts

| Role | Department | Email | Username | Password |
|---|---|---|---|---|
| Citizen | – | `citizen@sanket.gov.in` | `citizen` | `123456` |
| Ward Officer | Road Maintenance | `officer.road@sanket.gov.in` | `officer_road` | `123456` |
| Ward Officer | Water Supply | `officer.water@sanket.gov.in` | `officer_water` | `123456` |
| Ward Officer | Drainage | `officer.drainage@sanket.gov.in` | `officer_drainage` | `123456` |
| Ward Officer | Waste Management | `officer.waste@sanket.gov.in` | `officer_waste` | `123456` |
| Ward Officer | Electrical | `officer.electrical@sanket.gov.in` | `officer_electrical` | `123456` |
| Ward Officer | All Departments (Commissioner) | `commissioner@sanket.gov.in` | `commissioner` | `123456` |

---

## 5. Run Automated System Tests

Run the end-to-end integration suite (uses an isolated temporary SQLite database so `sanket.db` data stays intact):

```powershell
cd c:\Users\zaina\Desktop\sanket-project
& "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" test_system.py
```
