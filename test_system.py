"""
SANKET Phase 12 Comprehensive End-to-End Integration Test Suite.

Exercises every FastAPI route, RBAC dependency, cookie jar session, SQLite3
persistence layer, NLP classification/routing, ProblemChain detection, SEEN
accountability, 9-stage lifecycle tracker, Alerts, and Flet SanketApiClient
against an isolated temporary SQLite DB and uploads directory (zero production
data modified, zero OS sockets required).
"""

import base64
import inspect
import json
import os
import tempfile
import unittest
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from fastapi import HTTPException, Response
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel
from starlette.requests import Request

from app import SanketApiClient
from backend import database as db
from backend import main


PNG_VALID_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + b"SANKET_TEST_IMAGE_DATA"
PNG_VALID_B64 = "data:image/png;base64," + base64.b64encode(PNG_VALID_BYTES).decode("ascii")


class ClientResponse:
    """Lightweight requests.Response-compatible response wrapper."""

    def __init__(self, status_code: int, payload: Any = None, headers: Optional[Dict[str, str]] = None, file_path: str = "") -> None:
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self.file_path = file_path

    def json(self) -> Any:
        return self._payload


class SyncFastAPIClient:
    """
    Deterministic synchronous router + cookie-jar client over `main.app`.
    Resolves exact FastAPI APIRoutes, evaluates `Depends(...)`, Pydantic body models,
    query parameters, `Response` cookies, `FileResponse`, and `RedirectResponse`
    without opening Windows loopback sockets.
    """

    def __init__(self, fastapi_app) -> None:
        self.app = fastapi_app
        self.cookies: Dict[str, str] = {}

    def _find_route(self, method: str, path: str):
        for route in self.app.routes:
            if not isinstance(route, APIRoute):
                continue
            if method.upper() not in route.methods:
                continue
            match, child_scope = route.matches({"type": "http", "method": method.upper(), "path": path})
            if match.name == "FULL":
                return route, child_scope.get("path_params", {})
        return None, {}

    def _build_request(self, method: str, path: str, query_string: str = "") -> Request:
        headers = []
        if self.cookies:
            cookie_str = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
            headers.append((b"cookie", cookie_str.encode("utf-8")))
        return Request({
            "type": "http",
            "method": method.upper(),
            "path": path,
            "query_string": query_string.encode("utf-8"),
            "headers": headers,
            "client": ("127.0.0.1", 0),
        })

    def _extract_cookies(self, resp_obj: Any) -> None:
        if not hasattr(resp_obj, "raw_headers"):
            return
        for key, val in resp_obj.raw_headers:
            if key.lower() == b"set-cookie":
                sc = SimpleCookie()
                sc.load(val.decode("utf-8"))
                for name, morsel in sc.items():
                    if morsel.value == "" or morsel.get("max-age") == "0":
                        self.cookies.pop(name, None)
                    else:
                        self.cookies[name] = morsel.value

    def request(self, method: str, url: str, params: Optional[Dict[str, Any]] = None, json: Optional[Dict[str, Any]] = None) -> ClientResponse:
        parsed = urlparse(url)
        path = parsed.path or "/"
        qs_dict = {k: v[-1] for k, v in parse_qs(parsed.query).items()}
        if params:
            qs_dict.update({k: str(v) for k, v in params.items()})
        query_str = "&".join(f"{k}={v}" for k, v in qs_dict.items())

        route, path_params = self._find_route(method, path)
        if not route:
            return ClientResponse(404, {"detail": f"Route not found: {method} {path}"})

        req = self._build_request(method, path, query_str)
        fastapi_resp = Response()
        kwargs: Dict[str, Any] = {}

        try:
            sig = inspect.signature(route.endpoint)
            dependant = route.dependant
            dep_by_name = {d.name: d for d in dependant.dependencies}

            for param_name, param in sig.parameters.items():
                ann = param.annotation
                if param_name in path_params:
                    val = path_params[param_name]
                    kwargs[param_name] = int(val) if ann is int else str(val)
                elif param_name in dep_by_name:
                    dep_fn = dep_by_name[param_name].call
                    dep_sig = inspect.signature(dep_fn)
                    dep_kwargs = {"request": req} if "request" in dep_sig.parameters else {}
                    kwargs[param_name] = dep_fn(**dep_kwargs)
                elif ann is Request:
                    kwargs[param_name] = req
                elif ann is Response:
                    kwargs[param_name] = fastapi_resp
                elif isinstance(ann, type) and issubclass(ann, BaseModel):
                    kwargs[param_name] = ann(**(json or {}))
                elif param_name in qs_dict:
                    kwargs[param_name] = qs_dict[param_name]
                elif param.default is not inspect._empty:
                    kwargs[param_name] = param.default

            result = route.endpoint(**kwargs)
            self._extract_cookies(fastapi_resp)

            if isinstance(result, RedirectResponse):
                self._extract_cookies(result)
                loc = result.headers.get("location", "")
                return ClientResponse(result.status_code, None, {"location": loc})
            if isinstance(result, FileResponse):
                self._extract_cookies(result)
                return ClientResponse(result.status_code, None, dict(result.headers), file_path=str(result.path))
            return ClientResponse(200, result)
        except HTTPException as exc:
            return ClientResponse(exc.status_code, {"detail": exc.detail})

    def get(self, url: str, params=None, timeout=10, follow_redirects=False) -> ClientResponse:
        return self.request("GET", url, params=params)

    def post(self, url: str, json=None, timeout=10) -> ClientResponse:
        return self.request("POST", url, json=json)

    def delete(self, url: str, timeout=10) -> ClientResponse:
        return self.request("DELETE", url)


class TestSanketSystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls._orig_db = db.DB_FILE
        cls._orig_uploads = main.UPLOADS_DIR

        db.DB_FILE = os.path.join(cls._tmpdir.name, "test_sanket.db")
        test_uploads = os.path.join(cls._tmpdir.name, "uploads")
        os.makedirs(test_uploads, exist_ok=True)
        main.UPLOADS_DIR = test_uploads

        main.ACTIVE_OTPS.clear()
        main.ACTIVE_PHOTO_DRAFTS.clear()
        main.ACTIVE_LOCATION_DRAFTS.clear()
        main.REVOKED_SESSION_IDS.clear()
        db.init_db()

    @classmethod
    def tearDownClass(cls) -> None:
        db.DB_FILE = cls._orig_db
        main.UPLOADS_DIR = cls._orig_uploads
        cls._tmpdir.cleanup()

    def _login(self, client: SyncFastAPIClient, identifier: str, username: str, password: str, role: str) -> ClientResponse:
        return client.post(
            "/api/login",
            json={"identifier": identifier, "username": username, "password": password, "selected_role": role},
        )

    def test_01_public_routes_and_unauthenticated_guards(self) -> None:
        tc = SyncFastAPIClient(main.app)
        health = tc.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["status"], "ok")

        for pub in ("/", "/login.html", "/officer-login.html", "/register.html"):
            self.assertEqual(tc.get(pub).status_code, 200, pub)

        # Unauthenticated direct URL access must never expose protected dashboards
        for protected_citizen in ("/index.html", "/file-complaint.html", "/track.html", "/alerts.html"):
            r = tc.get(protected_citizen)
            self.assertEqual(r.status_code, 302, f"Expected redirect for {protected_citizen}")
            self.assertIn("/login", r.headers["location"])

        for protected_officer in ("/officer.html", "/officer-dashboard.html"):
            r = tc.get(protected_officer)
            self.assertEqual(r.status_code, 403, f"Expected 403 Access Denied for {protected_officer}")

        self.assertEqual(tc.get("/api/citizen/summary").status_code, 403)
        self.assertEqual(tc.get("/api/officer/dashboard-data").status_code, 403)

    def test_02_registration_otp_and_login_security(self) -> None:
        tc = SyncFastAPIClient(main.app)
        bad_phone = tc.post(
            "/api/send-otp",
            json={
                "name": "Test User",
                "username": "testuser1",
                "email": "testuser1@example.com",
                "phone": "123",
            },
        )
        self.assertEqual(bad_phone.status_code, 400)

        otp_req = tc.post(
            "/api/send-otp",
            json={
                "name": "Asha Verma",
                "username": "asha_verma",
                "email": "asha.verma@example.com",
                "phone": "9998887771",
            },
        )
        self.assertEqual(otp_req.status_code, 200)
        demo_otp = otp_req.json()["otp"]

        weak = tc.post(
            "/api/verify-otp",
            json={
                "name": "Asha Verma",
                "username": "asha_verma",
                "email": "asha.verma@example.com",
                "phone": "9998887771",
                "password": "weak",
                "otp": demo_otp,
            },
        )
        self.assertEqual(weak.status_code, 400)

        bad_otp = tc.post(
            "/api/verify-otp",
            json={
                "name": "Asha Verma",
                "username": "asha_verma",
                "email": "asha.verma@example.com",
                "phone": "9998887771",
                "password": "Sanket@2026",
                "otp": "000000",
            },
        )
        self.assertEqual(bad_otp.status_code, 400)

        ok_reg = tc.post(
            "/api/verify-otp",
            json={
                "name": "Asha Verma",
                "username": "asha_verma",
                "email": "asha.verma@example.com",
                "phone": "9998887771",
                "password": "Sanket@2026",
                "otp": demo_otp,
            },
        )
        self.assertEqual(ok_reg.status_code, 200)

        # Role mismatch enforcement
        mismatch_cit = self._login(tc, "asha.verma@example.com", "asha_verma", "Sanket@2026", "Officer")
        self.assertEqual(mismatch_cit.status_code, 403)
        mismatch_off = self._login(tc, "officer.water@sanket.gov.in", "officer_water", "123456", "Citizen")
        self.assertEqual(mismatch_off.status_code, 403)

        bad_pw = self._login(tc, "asha.verma@example.com", "asha_verma", "WrongPass!9", "Citizen")
        self.assertEqual(bad_pw.status_code, 401)

    def test_03_rbac_and_direct_url_protection(self) -> None:
        citizen_tc = SyncFastAPIClient(main.app)
        self.assertEqual(
            self._login(citizen_tc, "citizen@sanket.gov.in", "citizen", "123456", "Citizen").status_code,
            200,
        )
        self.assertEqual(citizen_tc.get("/index.html").status_code, 200)
        self.assertEqual(citizen_tc.get("/track.html").status_code, 200)
        self.assertEqual(citizen_tc.get("/alerts.html").status_code, 200)

        # Citizen blocked from Officer HTML & Officer APIs
        self.assertEqual(citizen_tc.get("/officer.html").status_code, 403)
        self.assertEqual(citizen_tc.get("/api/officer/dashboard-data").status_code, 403)
        self.assertEqual(citizen_tc.get("/api/officer/intelligence").status_code, 403)

        # Officer redirected away from Citizen pages to Officer Dashboard
        off_tc = SyncFastAPIClient(main.app)
        self.assertEqual(
            self._login(off_tc, "officer.road@sanket.gov.in", "officer_road", "123456", "Officer").status_code,
            200,
        )
        self.assertEqual(off_tc.get("/officer.html").status_code, 200)
        r_redir = off_tc.get("/index.html")
        self.assertEqual(r_redir.status_code, 302)
        self.assertIn("/officer-dashboard", r_redir.headers["location"])

    def test_04_validation_and_error_handling_edges(self) -> None:
        tc = SyncFastAPIClient(main.app)
        self._login(tc, "citizen@sanket.gov.in", "citizen", "123456", "Citizen")

        bad_img = tc.post(
            "/api/upload-photo",
            json={"image_base64": "data:image/png;base64," + base64.b64encode(b"NOT_A_REAL_PNG_BYTES").decode(), "filename": "fake.png"},
        )
        self.assertEqual(bad_img.status_code, 400)

        big_b64 = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * (5 * 1024 * 1024 + 50)).decode()
        big_img = tc.post("/api/upload-photo", json={"image_base64": big_b64, "filename": "huge.png"})
        self.assertEqual(big_img.status_code, 400)

        no_photo = tc.post(
            "/api/submit-complaint",
            json={
                "raw_text": "Large dangerous pothole on main road junction since four days.",
                "formal_draft": "Formal petition draft for pothole repair.",
                "ward": "Ward 12",
                "landmark": "Main Road",
                "gps_lat": 12.97,
                "gps_lng": 77.59,
                "photo_url": "",
            },
        )
        self.assertEqual(no_photo.status_code, 400)

        short_nlp = tc.post("/api/smart-analyze", json={"raw_text": "short"})
        self.assertEqual(short_nlp.status_code, 400)

    def test_05_full_citizen_officer_problemchain_seen_and_tracker_e2e(self) -> None:
        cit_tc = SyncFastAPIClient(main.app)
        self.assertEqual(
            self._login(cit_tc, "citizen@sanket.gov.in", "citizen", "123456", "Citizen").status_code,
            200,
        )

        # 1. Step 2 photo + Step 3 location + Step 4 NLP & Submit Complaint #1 (Water Leakage)
        up1 = cit_tc.post("/api/upload-photo", json={"image_base64": PNG_VALID_B64, "filename": "leak.png"})
        self.assertEqual(up1.status_code, 200)
        photo1 = up1.json()["url"]

        loc1 = cit_tc.post(
            "/api/citizen/location-draft",
            json={"ward": "Ward 12", "landmark": "Clock Tower Junction", "gps_lat": 12.9716, "gps_lng": 77.5946},
        )
        self.assertEqual(loc1.status_code, 200)

        ana_missing = cit_tc.post(
            "/api/smart-analyze",
            json={
                "raw_text": "Water supply pipeline is leaking badly on the street right now.",
                "ward": "Ward 12",
                "landmark": "Clock Tower Junction",
                "gps_lat": 12.9716,
                "gps_lng": 77.5946,
            },
        )
        self.assertEqual(ana_missing.status_code, 200)
        self.assertTrue(ana_missing.json()["missing_info_required"])

        ana1 = cit_tc.post(
            "/api/smart-analyze",
            json={
                "raw_text": "Main water supply pipeline leaking heavily near Clock Tower Junction for 3 days.",
                "ward": "Ward 12",
                "landmark": "Clock Tower Junction",
                "gps_lat": 12.9716,
                "gps_lng": 77.5946,
                "additional_details": "Continuous leak 3 days",
            },
        )
        self.assertEqual(ana1.status_code, 200)
        self.assertEqual(ana1.json()["department"], "Water Supply")
        self.assertFalse(ana1.json()["missing_info_required"])

        sub1 = cit_tc.post(
            "/api/submit-complaint",
            json={
                "raw_text": "Main water supply pipeline leaking heavily near Clock Tower Junction for 3 days.",
                "formal_draft": ana1.json()["formal_draft"],
                "ward": "Ward 12",
                "landmark": "Clock Tower Junction",
                "gps_lat": 12.9716,
                "gps_lng": 77.5946,
                "photo_url": photo1,
                "additional_details": "Continuous leak 3 days",
                "department": "Electrical",  # Tampered client dept overridden by backend
            },
        )
        self.assertEqual(sub1.status_code, 200)
        sub1_data = sub1.json()
        self.assertEqual(sub1_data["department"], "Water Supply")
        t1 = sub1_data["ticket_number"]
        id1 = sub1_data["complaint"]["id"]

        # Duplicate identical submission immediately rejected with 409
        cit_tc.post("/api/upload-photo", json={"image_base64": PNG_VALID_B64, "filename": "leak_dup.png"})
        cit_tc.post(
            "/api/citizen/location-draft",
            json={"ward": "Ward 12", "landmark": "Clock Tower Junction", "gps_lat": 12.9716, "gps_lng": 77.5946},
        )
        sub_dup_url = cit_tc.get("/api/citizen/photo-status").json()["photo_url"]
        sub_dup = cit_tc.post(
            "/api/submit-complaint",
            json={
                "raw_text": "Main water supply pipeline leaking heavily near Clock Tower Junction for 3 days.",
                "formal_draft": ana1.json()["formal_draft"],
                "ward": "Ward 12",
                "landmark": "Clock Tower Junction",
                "gps_lat": 12.9716,
                "gps_lng": 77.5946,
                "photo_url": sub_dup_url,
            },
        )
        self.assertEqual(sub_dup.status_code, 409)

        # 2. Submit Complaint #2 (Nearby Road Damage / Pothole -> Triggers ProblemChain with #1)
        up2 = cit_tc.post("/api/upload-photo", json={"image_base64": PNG_VALID_B64, "filename": "pothole.png"})
        photo2 = up2.json()["url"]
        cit_tc.post(
            "/api/citizen/location-draft",
            json={"ward": "Ward 12", "landmark": "Clock Tower Circle", "gps_lat": 12.9719, "gps_lng": 77.5948},
        )
        sub2 = cit_tc.post(
            "/api/submit-complaint",
            json={
                "raw_text": "Large deep pothole and sinking damaged road near Clock Tower Circle since 4 days.",
                "formal_draft": "Formal petition: Road damage pothole repair required.",
                "ward": "Ward 12",
                "landmark": "Clock Tower Circle",
                "gps_lat": 12.9719,
                "gps_lng": 77.5948,
                "photo_url": photo2,
                "additional_details": "4 days",
            },
        )
        self.assertEqual(sub2.status_code, 200)
        self.assertEqual(sub2.json()["department"], "Roads and Infrastructure")

        # 3. Officer Portal Verification (Water Officer + Electrical Officer cross-dept RBAC)
        water_tc = SyncFastAPIClient(main.app)
        self._login(water_tc, "officer.water@sanket.gov.in", "officer_water", "123456", "Officer")

        q_resp = water_tc.get("/api/officer/dashboard-data")
        self.assertEqual(q_resp.status_code, 200)
        water_rows = q_resp.json()["complaints"]
        self.assertTrue(all(c["department"] == "Water Supply" for c in water_rows))
        target_row = next(c for c in water_rows if c["id"] == id1)
        self.assertIsNone(target_row["seen_at"])

        # Opening details automatically triggers SEEN
        open1 = water_tc.get(f"/api/officer/complaints/{id1}")
        self.assertEqual(open1.status_code, 200)
        self.assertTrue(open1.json()["newly_marked_seen"])
        first_seen_at = open1.json()["complaint"]["seen_at"]
        self.assertIsNotNone(first_seen_at)

        # ProblemChain alert exists & can be investigated
        intel = water_tc.get("/api/officer/intelligence").json()
        self.assertGreaterEqual(len(intel["problemchain_alerts"]), 1)
        pc_id = intel["problemchain_alerts"][0]["id"]
        pc_upd = water_tc.post(
            f"/api/officer/problemchain/{pc_id}/investigate",
            json={"status": "Under Investigation", "investigation_notes": "Joint Water & Road crew inspecting."},
        )
        self.assertEqual(pc_upd.status_code, 200)
        self.assertEqual(pc_upd.json()["alert"]["status"], "Under Investigation")

        # Electrical officer gets 403 on Water complaint and Water-Road ProblemChain alert
        elec_tc = SyncFastAPIClient(main.app)
        self._login(elec_tc, "officer.electrical@sanket.gov.in", "officer_electrical", "123456", "Officer")
        self.assertEqual(elec_tc.get(f"/api/officer/complaints/{id1}").status_code, 403)
        self.assertEqual(
            elec_tc.post(
                f"/api/officer/problemchain/{pc_id}/investigate",
                json={"status": "Resolved", "investigation_notes": "Unauthorized"},
            ).status_code,
            403,
        )

        # Officer updates worker & lifecycle to Resolved
        res_img = water_tc.post("/api/officer/upload-resolution-photo", json={"image_base64": PNG_VALID_B64, "filename": "fixed.png"})
        self.assertEqual(res_img.status_code, 200)
        upd_resp = water_tc.post(
            f"/api/officer/complaints/{id1}/update",
            json={
                "status": "Resolved",
                "assigned_worker": "Mahesh Babu",
                "worker_phone": "9811112222",
                "officer_remarks": "Valve coupling repaired.",
                "resolution_notes": "Pressure stabilized and sealed.",
                "resolution_photo_url": res_img.json()["url"],
            },
        )
        self.assertEqual(upd_resp.status_code, 200)
        self.assertEqual(upd_resp.json()["complaint"]["seen_at"], first_seen_at)

        # 4. Citizen live 9-stage tracker & Alerts verify changes cleanly
        track_res = cit_tc.get(f"/api/citizen/complaints/{t1}")
        self.assertEqual(track_res.status_code, 200)
        comp_view = track_res.json()["complaint"]
        self.assertEqual(comp_view["status"], "Resolved")
        self.assertEqual(comp_view["seen_at"], first_seen_at)
        self.assertEqual(comp_view["assigned_worker"], "Mahesh Babu")
        self.assertEqual(len(comp_view["timeline"]), 9)
        self.assertEqual(comp_view["timeline"][7]["stage"], "Resolved")
        self.assertEqual(comp_view["timeline"][7]["state"], "current")
        self.assertEqual(comp_view["timeline"][8]["stage"], "Closed")
        self.assertEqual(comp_view["timeline"][8]["state"], "pending")

        alerts_res = cit_tc.get("/api/citizen/notifications")
        self.assertEqual(alerts_res.status_code, 200)
        self.assertGreaterEqual(alerts_res.json()["unread_count"], 2)

        # Cross-citizen isolation
        other_tc = SyncFastAPIClient(main.app)
        self._login(other_tc, "asha.verma@example.com", "asha_verma", "Sanket@2026", "Citizen")
        self.assertEqual(other_tc.get(f"/api/citizen/complaints/{t1}").status_code, 403)

    def test_06_flet_mobile_api_client_integration(self) -> None:
        tc = SyncFastAPIClient(main.app)
        mobile_client = SanketApiClient(base_url="", session=tc)

        login_res = mobile_client.login("citizen@sanket.gov.in", "123456", "Citizen")
        self.assertEqual(login_res["user"]["username"], "citizen")
        summary = mobile_client.get_citizen_summary()
        self.assertIn("summary", summary)

        sample_img = Path(main.UPLOADS_DIR) / "mobile_sample.png"
        sample_img.write_bytes(PNG_VALID_BYTES)
        up = mobile_client.upload_photo_file(str(sample_img))
        self.assertIn("url", up)

        mobile_client.confirm_location("", "Gandhi Bazar", 12.9450, 77.5710)
        analysis = mobile_client.smart_analyze(
            "Streetlight poles are not working near Gandhi Bazar for 5 days.",
            "",
            "Gandhi Bazar",
            12.9450,
            77.5710,
            "5 days dark street",
        )
        self.assertEqual(analysis["department"], "Street Lighting and Electrical Maintenance")
        self.assertFalse(analysis["missing_info_required"])

        created = mobile_client.submit_complaint({
            "raw_text": "Streetlight poles are not working near Gandhi Bazar for 5 days.",
            "formal_draft": analysis["formal_draft"],
            "ward": "",
            "landmark": "Gandhi Bazar",
            "gps_lat": 12.9450,
            "gps_lng": 77.5710,
            "photo_url": up["url"],
            "additional_details": "5 days dark street",
        })
        tracked = mobile_client.get_citizen_complaints(search=created["ticket_number"])
        self.assertEqual(len(tracked["complaints"]), 1)
        self.assertEqual(tracked["complaints"][0]["ticket_number"], created["ticket_number"])

        # Mobile Officer Login (Email + Password only, without username)
        off_mobile = SanketApiClient(base_url="", session=SyncFastAPIClient(main.app))
        off_login = off_mobile.login("officer.electrical@sanket.gov.in", "123456", "Officer")
        self.assertEqual(off_login["user"]["department"], "Electrical")
        dash = off_mobile.get_officer_dashboard()
        elec_id = created["complaint"]["id"]
        insp = off_mobile.open_officer_complaint(elec_id)
        self.assertTrue(insp["newly_marked_seen"])
        upd = off_mobile.update_officer_complaint(elec_id, {"status": "Work in Progress", "assigned_worker": "Suresh Lineman"})
        self.assertEqual(upd["complaint"]["status"], "Work in Progress")

    def test_07_username_removed_and_optional_ward_location_ui(self) -> None:
        # Both Email & Phone login without username succeed on Citizen & Officer portals
        cit_tc = SyncFastAPIClient(main.app)
        res_phone = cit_tc.post("/api/login", json={"identifier": "9876543210", "password": "123456", "selected_role": "Citizen"})
        self.assertEqual(res_phone.status_code, 200)

        off_tc = SyncFastAPIClient(main.app)
        res_off = off_tc.post("/api/login", json={"identifier": "9811122233", "password": "123456", "selected_role": "Officer"})
        self.assertEqual(res_off.status_code, 200)

        # Verify UI forms no longer render username fields or mandatory ward input
        cit_html = Path("static/login.html").read_text(encoding="utf-8")
        off_html = Path("static/officer-login.html").read_text(encoding="utf-8")
        step3_html = Path("templates/file-complaint-step3.html").read_text(encoding="utf-8")
        self.assertNotIn("login-username", cit_html)
        self.assertNotIn("officer-username", off_html)
        self.assertNotIn("ward-input", step3_html)
        self.assertIn("fallbackApproxLocation", step3_html)
        self.assertIn("btn-search-address", step3_html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
