"""
SANKET Mobile & Desktop Client Application (Python Flet 0.28+).

Communicates via cookie-authenticated HTTP sessions with the SANKET FastAPI backend
for Citizen grievance filing, mandatory photo & location capture, live 9-stage
progress tracking, SEEN alerts, and Ward Officer complaint & ProblemChain management.
"""

import base64
import os
from typing import Any, Dict, List, Optional

import flet as ft
import requests

API_BASE_URL = os.environ.get("SANKET_API_URL", "http://127.0.0.1:8000").rstrip("/")

GREEN_PRIMARY = "#16A34A"
GREEN_DARK = "#14532D"
GREEN_LIGHT = "#DCFCE7"
BG_PAGE = "#F8FAFC"


class SanketApiClient:
    """Thin HTTP session client speaking directly to the SANKET FastAPI API."""

    def __init__(self, base_url: str = API_BASE_URL, session: Any = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.http = session if session is not None else requests.Session()
        self.user: Optional[Dict[str, Any]] = None

    def _url(self, path: str) -> str:
        if self.base_url == "":
            return path
        return f"{self.base_url}{path}"

    def _parse(self, resp: Any) -> Dict[str, Any]:
        try:
            data = resp.json()
        except Exception:
            data = {"detail": f"HTTP {resp.status_code}"}
        if resp.status_code >= 400:
            raise RuntimeError(data.get("detail") or f"Request failed ({resp.status_code})")
        return data

    def login(self, identifier: str, password: str, role: str, username: str = "") -> Dict[str, Any]:
        resp = self.http.post(
            self._url("/api/login"),
            json={
                "identifier": identifier,
                "username": username,
                "password": password,
                "selected_role": role,
            },
            timeout=10,
        )
        data = self._parse(resp)
        self.user = data.get("user")
        return data

    def logout(self, role: str) -> None:
        try:
            self.http.post(self._url("/api/logout"), json={"role": role}, timeout=5)
        finally:
            self.user = None

    def send_otp(self, name: str, username: str, email: str, phone: str) -> Dict[str, Any]:
        resp = self.http.post(
            self._url("/api/send-otp"),
            json={
                "name": name,
                "username": username,
                "email": email,
                "phone": phone,
            },
            timeout=10,
        )
        return self._parse(resp)

    def verify_otp(self, name: str, username: str, email: str, phone: str, password: str, otp: str) -> Dict[str, Any]:
        resp = self.http.post(
            self._url("/api/verify-otp"),
            json={
                "name": name,
                "username": username,
                "email": email,
                "phone": phone,
                "password": password,
                "otp": otp,
            },
            timeout=10,
        )
        return self._parse(resp)

    def get_citizen_summary(self) -> Dict[str, Any]:
        return self._parse(self.http.get(self._url("/api/citizen/summary"), timeout=10))

    def upload_photo_file(self, file_path: str) -> Dict[str, Any]:
        with open(file_path, "rb") as f:
            raw_bytes = f.read()
        ext = os.path.splitext(file_path)[1].lower().lstrip(".") or "png"
        mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
        b64_str = f"data:{mime};base64," + base64.b64encode(raw_bytes).decode("ascii")
        resp = self.http.post(
            self._url("/api/upload-photo"),
            json={"image_base64": b64_str, "filename": os.path.basename(file_path)},
            timeout=15,
        )
        return self._parse(resp)

    def confirm_location(self, ward: str, landmark: str, gps_lat: float, gps_lng: float) -> Dict[str, Any]:
        resp = self.http.post(
            self._url("/api/citizen/location-draft"),
            json={"ward": ward, "landmark": landmark, "gps_lat": gps_lat, "gps_lng": gps_lng},
            timeout=10,
        )
        return self._parse(resp)

    def smart_analyze(
        self,
        raw_text: str,
        ward: str,
        landmark: str,
        gps_lat: float,
        gps_lng: float,
        additional_details: str = "",
    ) -> Dict[str, Any]:
        resp = self.http.post(
            self._url("/api/smart-analyze"),
            json={
                "raw_text": raw_text,
                "ward": ward,
                "landmark": landmark,
                "gps_lat": gps_lat,
                "gps_lng": gps_lng,
                "additional_details": additional_details,
            },
            timeout=10,
        )
        return self._parse(resp)

    def submit_complaint(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        resp = self.http.post(self._url("/api/submit-complaint"), json=payload, timeout=10)
        return self._parse(resp)

    def get_citizen_complaints(self, search: str = "") -> Dict[str, Any]:
        params = {"q": search} if search else None
        return self._parse(self.http.get(self._url("/api/citizen/complaints"), params=params, timeout=10))

    def get_citizen_notifications(self) -> Dict[str, Any]:
        return self._parse(self.http.get(self._url("/api/citizen/notifications"), timeout=10))

    def get_officer_dashboard(self) -> Dict[str, Any]:
        return self._parse(self.http.get(self._url("/api/officer/dashboard-data"), timeout=10))

    def open_officer_complaint(self, complaint_id: int) -> Dict[str, Any]:
        return self._parse(self.http.get(self._url(f"/api/officer/complaints/{complaint_id}"), timeout=10))

    def update_officer_complaint(self, complaint_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        resp = self.http.post(
            self._url(f"/api/officer/complaints/{complaint_id}/update"),
            json=payload,
            timeout=10,
        )
        return self._parse(resp)

    def get_officer_intelligence(self) -> Dict[str, Any]:
        return self._parse(self.http.get(self._url("/api/officer/intelligence"), timeout=10))


def build_sanket_mobile_app(page: ft.Page) -> None:
    """Mount SANKET Flet UI screens onto the active Flet Page."""
    page.title = "SANKET – Citizen & Officer Mobile App"
    page.bgcolor = BG_PAGE
    page.theme_mode = ft.ThemeMode.LIGHT
    page.scroll = ft.ScrollMode.AUTO
    page.padding = 16
    page.window_width = 430
    page.window_height = 820

    client = SanketApiClient()
    state: Dict[str, Any] = {
        "selected_role": "Citizen",
        "draft_text": "",
        "photo_url": "",
        "ward": "",
        "landmark": "",
        "gps_lat": 12.9716,
        "gps_lng": 77.5946,
        "analysis": None,
    }

    root = ft.Column(spacing=14, expand=True)
    page.add(root)

    def show_banner(msg: str, is_error: bool = False) -> None:
        page.snack_bar = ft.SnackBar(
            ft.Text(msg, color="#FFFFFF"),
            bgcolor="#DC2626" if is_error else GREEN_PRIMARY,
        )
        page.snack_bar.open = True
        page.update()

    def header_bar(title: str, subtitle: str, back_fn=None) -> ft.Container:
        row_items: List[ft.Control] = []
        if back_fn:
            row_items.append(
                ft.IconButton(
                    icon=ft.Icons.ARROW_BACK,
                    icon_color="#FFFFFF",
                    on_click=lambda _: back_fn(),
                )
            )
        row_items.append(
            ft.Column(
                [
                    ft.Text(title, size=18, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
                    ft.Text(subtitle, size=12, color=GREEN_LIGHT),
                ],
                spacing=2,
                expand=True,
            )
        )
        return ft.Container(
            bgcolor=GREEN_DARK,
            border_radius=16,
            padding=14,
            content=ft.Row(row_items, alignment=ft.MainAxisAlignment.START),
        )

    def show_role_select() -> None:
        root.controls.clear()
        root.controls.extend([
            header_bar("SANKET", "Your City, Your Voice."),
            ft.Text("Select Your Role", size=20, weight=ft.FontWeight.BOLD, color=GREEN_DARK),
            ft.Card(
                content=ft.Container(
                    padding=16,
                    content=ft.Column([
                        ft.Text("Citizen", size=17, weight=ft.FontWeight.BOLD, color=GREEN_DARK),
                        ft.Text("Report municipal issues with photo & GPS and track 9-stage progress live."),
                        ft.ElevatedButton(
                            "Continue as Citizen",
                            bgcolor=GREEN_PRIMARY,
                            color="#FFFFFF",
                            on_click=lambda _: open_login("Citizen"),
                        ),
                    ]),
                )
            ),
            ft.Card(
                content=ft.Container(
                    padding=16,
                    content=ft.Column([
                        ft.Text("Ward Officer", size=17, weight=ft.FontWeight.BOLD, color=GREEN_DARK),
                        ft.Text("Inspect department queue, mark SEEN, update progress, and resolve ProblemChain alerts."),
                        ft.ElevatedButton(
                            "Continue as Ward Officer",
                            bgcolor=GREEN_DARK,
                            color="#FFFFFF",
                            on_click=lambda _: open_login("Officer"),
                        ),
                    ]),
                )
            ),
        ])
        page.update()

    def open_login(role: str) -> None:
        state["selected_role"] = role
        ident_f = ft.TextField(label="Email or 10-digit Mobile", border_radius=12)
        pass_f = ft.TextField(label="Password", password=True, can_reveal_password=True, border_radius=12)

        def on_login(_):
            try:
                client.login(ident_f.value or "", pass_f.value or "", role)
                if role == "Citizen":
                    show_citizen_home()
                else:
                    show_officer_dashboard()
            except Exception as exc:
                show_banner(str(exc), is_error=True)

        root.controls.clear()
        root.controls.extend([
            header_bar(f"{role} Login", "SANKET Secure Access", back_fn=show_role_select),
            ident_f,
            pass_f,
            ft.ElevatedButton(
                f"Login as {role}",
                bgcolor=GREEN_PRIMARY,
                color="#FFFFFF",
                height=46,
                on_click=on_login,
            ),
        ])
        if role == "Citizen":
            root.controls.append(
                ft.TextButton("New Citizen? Register with Mobile OTP", on_click=lambda _: show_register())
            )
        page.update()

    def show_register() -> None:
        name_f = ft.TextField(label="Full Name")
        user_f = ft.TextField(label="Username")
        email_f = ft.TextField(label="Email")
        phone_f = ft.TextField(label="10-Digit Mobile", max_length=10)
        pass_f = ft.TextField(label="Password (1st Uppercase, 9+ chars, special char)", password=True)
        otp_f = ft.TextField(label="6-Digit OTP", visible=False)
        verify_btn = ft.ElevatedButton("Verify OTP & Register", bgcolor=GREEN_DARK, color="#FFFFFF", visible=False)

        def on_send_otp(_):
            try:
                res = client.send_otp(name_f.value or "", user_f.value or "", email_f.value or "", phone_f.value or "")
                otp_f.visible = True
                verify_btn.visible = True
                show_banner(f"OTP Sent (Demo OTP: {res.get('otp', '')})")
            except Exception as exc:
                show_banner(str(exc), is_error=True)

        def on_verify(_):
            try:
                client.verify_otp(
                    name_f.value or "",
                    user_f.value or "",
                    email_f.value or "",
                    phone_f.value or "",
                    pass_f.value or "",
                    otp_f.value or "",
                )
                show_banner("Account created! Please login.")
                open_login("Citizen")
            except Exception as exc:
                show_banner(str(exc), is_error=True)

        verify_btn.on_click = on_verify
        root.controls.clear()
        root.controls.extend([
            header_bar("Citizen Registration", "Mobile OTP Verification", back_fn=lambda: open_login("Citizen")),
            name_f, user_f, email_f, phone_f, pass_f,
            ft.ElevatedButton("Send Mobile OTP", bgcolor=GREEN_PRIMARY, color="#FFFFFF", on_click=on_send_otp),
            otp_f,
            verify_btn,
        ])
        page.update()

    def show_citizen_home() -> None:
        try:
            summary = client.get_citizen_summary().get("summary", {})
        except Exception as exc:
            show_banner(str(exc), is_error=True)
            open_login("Citizen")
            return

        root.controls.clear()
        root.controls.extend([
            header_bar("Citizen Home", f"Welcome, {(client.user or {}).get('name', 'Citizen')}"),
            ft.Row([
                ft.Chip(label=ft.Text(f"Total: {summary.get('total', 0)}")),
                ft.Chip(label=ft.Text(f"In Progress: {summary.get('in_progress', 0)}")),
                ft.Chip(label=ft.Text(f"Resolved: {summary.get('resolved', 0)}")),
            ], wrap=True),
            ft.ElevatedButton("1. File New Complaint", bgcolor=GREEN_PRIMARY, color="#FFFFFF", height=48, on_click=lambda _: show_file_complaint_wizard()),
            ft.ElevatedButton("2. Live 9-Stage Tracker", bgcolor=GREEN_DARK, color="#FFFFFF", height=48, on_click=lambda _: show_citizen_tracker()),
            ft.OutlinedButton("3. Alerts & SEEN Notifications", height=44, on_click=lambda _: show_citizen_alerts()),
            ft.TextButton("Logout", on_click=lambda _: (client.logout("Citizen"), show_role_select())),
        ])
        page.update()

    def show_file_complaint_wizard() -> None:
        desc_f = ft.TextField(label="Step 1: Describe Problem in Your Own Words", multiline=True, min_lines=3, value=state["draft_text"])
        photo_status = ft.Text(
            f"Photo ready: {state['photo_url']}" if state["photo_url"] else "Step 2: Mandatory photo evidence required",
            color=GREEN_DARK,
            size=12,
        )
        landmark_f = ft.TextField(label="Step 3: Landmark / Street Address", value=state["landmark"])
        lat_f = ft.TextField(label="GPS Latitude", value=str(state["gps_lat"]))
        lng_f = ft.TextField(label="GPS Longitude", value=str(state["gps_lng"]))
        extra_f = ft.TextField(label="Additional Details (if prompted by NLP)")
        nlp_result_txt = ft.Text("", size=12, color=GREEN_DARK)

        def on_pick_result(e: ft.FilePickerResultEvent):
            if not e.files:
                return
            try:
                res = client.upload_photo_file(e.files[0].path)
                state["photo_url"] = res["url"]
                photo_status.value = f"Uploaded: {res['filename']} ({res['size_bytes']} bytes)"
                show_banner("Photo uploaded successfully!")
            except Exception as exc:
                show_banner(str(exc), is_error=True)

        picker = ft.FilePicker(on_result=on_pick_result)
        if picker not in page.overlay:
            page.overlay.append(picker)

        def on_analyze(_):
            try:
                lat_val = float(lat_f.value or 12.9716)
                lng_val = float(lng_f.value or 77.5946)
                client.confirm_location("", landmark_f.value or "", lat_val, lng_val)
                analysis = client.smart_analyze(
                    desc_f.value or "",
                    "",
                    landmark_f.value or "",
                    lat_val,
                    lng_val,
                    extra_f.value or "",
                )
                state["analysis"] = analysis
                nlp_result_txt.value = (
                    f"Department: {analysis['department']} | Severity: {analysis['severity']}\n"
                    f"Missing Info: {analysis['missing_prompt'] or 'None — ready to submit'}"
                )
                page.update()
            except Exception as exc:
                show_banner(str(exc), is_error=True)

        def on_submit(_):
            if not state["photo_url"]:
                show_banner("Photo evidence is mandatory before submitting.", is_error=True)
                return
            try:
                lat_val = float(lat_f.value or 12.9716)
                lng_val = float(lng_f.value or 77.5946)
                client.confirm_location("", landmark_f.value or "", lat_val, lng_val)
                analysis = state["analysis"] or client.smart_analyze(
                    desc_f.value or "", "", landmark_f.value or "", lat_val, lng_val, extra_f.value or ""
                )
                res = client.submit_complaint({
                    "raw_text": desc_f.value or "",
                    "formal_draft": analysis["formal_draft"],
                    "ward": "",
                    "landmark": landmark_f.value or "",
                    "gps_lat": lat_val,
                    "gps_lng": lng_val,
                    "photo_url": state["photo_url"],
                    "additional_details": extra_f.value or "",
                })
                state["photo_url"] = ""
                state["analysis"] = None
                show_banner(f"Registered! Ticket {res['ticket_number']} -> {res['department']}")
                show_citizen_tracker()
            except Exception as exc:
                show_banner(str(exc), is_error=True)

        root.controls.clear()
        root.controls.extend([
            header_bar("File Complaint", "4-Step Smart Grievance Wizard", back_fn=show_citizen_home),
            desc_f,
            ft.ElevatedButton("Choose Photo Evidence (Mandatory)", on_click=lambda _: picker.pick_files(allow_multiple=False)),
            photo_status,
            landmark_f,
            ft.Row([ft.Container(lat_f, expand=True), ft.Container(lng_f, expand=True)]),
            extra_f,
            ft.ElevatedButton("Analyze & Preview Department Routing", bgcolor=GREEN_DARK, color="#FFFFFF", on_click=on_analyze),
            nlp_result_txt,
            ft.ElevatedButton("Submit Complaint", bgcolor=GREEN_PRIMARY, color="#FFFFFF", height=46, on_click=on_submit),
        ])
        page.update()

    def show_citizen_tracker() -> None:
        try:
            data = client.get_citizen_complaints()
        except Exception as exc:
            show_banner(str(exc), is_error=True)
            return

        root.controls.clear()
        root.controls.append(header_bar("9-Stage Live Tracker", "SEEN & Progress Visibility", back_fn=show_citizen_home))
        complaints = data.get("complaints", [])
        if not complaints:
            root.controls.append(ft.Text("No complaints filed yet."))
        for c in complaints:
            stage_lines = [
                f"{st['step']}. {st['stage']}: {st['state'].upper()} {('(' + st['timestamp'] + ')') if st['timestamp'] else ''}"
                for st in c.get("timeline", [])
            ]
            seen_txt = f"SEEN at {c['seen_at']} by {c.get('seen_by_officer_name', 'Officer')}" if c.get("seen_at") else "Unseen (Awaiting Officer)"
            root.controls.append(
                ft.Card(
                    content=ft.Container(
                        padding=14,
                        content=ft.Column([
                            ft.Text(f"{c['ticket_number']} — {c['category']}", weight=ft.FontWeight.BOLD, color=GREEN_DARK),
                            ft.Text(f"Dept: {c['department']} | Status: {c['status']} | {seen_txt}", size=12),
                            ft.Text("\n".join(stage_lines), size=11),
                        ]),
                    )
                )
            )
        root.controls.append(ft.OutlinedButton("Refresh Status", on_click=lambda _: show_citizen_tracker()))
        page.update()

    def show_citizen_alerts() -> None:
        try:
            data = client.get_citizen_notifications()
        except Exception as exc:
            show_banner(str(exc), is_error=True)
            return
        root.controls.clear()
        root.controls.append(header_bar("Citizen Alerts", f"Unread: {data.get('unread_count', 0)}", back_fn=show_citizen_home))
        for n in data.get("notifications", []):
            root.controls.append(
                ft.Card(
                    content=ft.Container(
                        padding=12,
                        content=ft.Column([
                            ft.Text(n["title"], weight=ft.FontWeight.BOLD, color=GREEN_DARK),
                            ft.Text(n["message"], size=12),
                            ft.Text(str(n.get("created_at", "")), size=10, color="#64748B"),
                        ]),
                    )
                )
            )
        page.update()

    def show_officer_dashboard() -> None:
        try:
            dash = client.get_officer_dashboard()
            intel = client.get_officer_intelligence()
        except Exception as exc:
            show_banner(str(exc), is_error=True)
            open_login("Officer")
            return

        root.controls.clear()
        root.controls.append(
            header_bar("Officer Portal", f"{dash['department']} ({dash['total_assigned']} Tickets)")
        )
        alerts = intel.get("problemchain_alerts", [])
        if alerts:
            root.controls.append(
                ft.Container(
                    bgcolor=GREEN_LIGHT,
                    border_radius=12,
                    padding=12,
                    content=ft.Text(
                        f"ProblemChain Alerts Detected: {len(alerts)} (Latest: {alerts[0]['root_cause_title']})",
                        weight=ft.FontWeight.BOLD,
                        color=GREEN_DARK,
                    ),
                )
            )
        for c in dash.get("complaints", []):
            cid = int(c["id"])
            seen_label = f"SEEN: {c['seen_at']}" if c.get("seen_at") else "UNSEEN"
            root.controls.append(
                ft.Card(
                    content=ft.Container(
                        padding=12,
                        content=ft.Column([
                            ft.Text(f"{c['ticket_number']} • {c['category']} ({c['status']})", weight=ft.FontWeight.BOLD),
                            ft.Text(f"{c['ward']} • {seen_label}", size=12),
                            ft.ElevatedButton(
                                "Open & Inspect (Triggers SEEN)",
                                bgcolor=GREEN_PRIMARY,
                                color="#FFFFFF",
                                on_click=lambda _, comp_id=cid: show_officer_inspect(comp_id),
                            ),
                        ]),
                    )
                )
            )
        root.controls.append(ft.TextButton("Logout", on_click=lambda _: (client.logout("Officer"), show_role_select())))
        page.update()

    def show_officer_inspect(complaint_id: int) -> None:
        try:
            res = client.open_officer_complaint(complaint_id)
        except Exception as exc:
            show_banner(str(exc), is_error=True)
            return
        c = res["complaint"]
        status_dd = ft.Dropdown(
            label="Lifecycle Stage",
            value=c["status"] if c["status"] in ("Seen", "Under Review", "Work in Progress", "Resolved", "Closed") else "Seen",
            options=[ft.dropdown.Option(s) for s in ("Seen", "Under Review", "Work in Progress", "Resolved", "Closed")],
        )
        worker_f = ft.TextField(label="Assigned Worker", value=c.get("assigned_worker", ""))
        remarks_f = ft.TextField(label="Officer Remarks", value=c.get("officer_remarks", ""), multiline=True)
        res_notes_f = ft.TextField(label="Resolution Notes", value=c.get("resolution_notes", ""), multiline=True)

        def on_save(_):
            try:
                client.update_officer_complaint(complaint_id, {
                    "status": status_dd.value,
                    "assigned_worker": worker_f.value or "",
                    "officer_remarks": remarks_f.value or "",
                    "resolution_notes": res_notes_f.value or "",
                })
                show_banner("Progress saved to SQLite!")
                show_officer_dashboard()
            except Exception as exc:
                show_banner(str(exc), is_error=True)

        root.controls.clear()
        root.controls.extend([
            header_bar(c["ticket_number"], f"SEEN: {c.get('seen_at', '')}", back_fn=show_officer_dashboard),
            ft.Text(c["raw_text"], size=13),
            status_dd,
            worker_f,
            remarks_f,
            res_notes_f,
            ft.ElevatedButton("Save Progress Update", bgcolor=GREEN_PRIMARY, color="#FFFFFF", on_click=on_save),
        ])
        page.update()

    show_role_select()


if __name__ == "__main__":
    ft.app(target=build_sanket_mobile_app)
