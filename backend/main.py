"""
FastAPI Application Server for SANKET.

Includes:
- Phase 1: Base server, SQLite3 initialization, /api/health
- Phase 2 + RBAC Update: Role Selection, separate Citizen & Ward Officer login flows,
  server-signed separate HTTPOnly session cookies, FastAPI RBAC guards,
  password reset with role check, and protected dashboard routes.
- Phase 3: Citizen Registration with Mobile OTP (/api/send-otp, /api/verify-otp)
"""

import base64
import hashlib
import hmac
import json
import os
import random
import re
import secrets
import time
import uuid
import requests as http_requests
from typing import Any, Dict, List, Optional
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .database import (
    COMPLAINT_LIFECYCLE_STAGES,
    DEPARTMENT_ALIASES,
    OFFICER_UPDATABLE_STAGES,
    authenticate_user,
    build_nine_stage_timeline,
    compute_complaint_sla_status,
    create_user,
    find_recent_duplicate_complaint,
    find_registration_conflict,
    get_all_complaints,
    get_citizen_complaints,
    get_citizen_dashboard_summary,
    get_citizen_notifications,
    get_complaint_by_id,
    get_complaint_by_ticket,
    get_complaint_history,
    get_complaints_by_tickets,
    get_complaints_for_department,
    get_problemchain_alert_by_id,
    get_problemchain_alerts,
    get_table_summary,
    get_user_by_contact,
    get_user_by_id,
    init_db,
    insert_complaint,
    mark_complaint_seen,
    mark_notifications_read,
    save_complaint_similarity_links,
    save_or_update_problemchain_alert,
    update_complaint_progress,
    update_problemchain_investigation,
    update_user_password,
)
from .nlp_engine import (
    CLUSTER_DISTANCE_THRESHOLD_KM,
    analyze_complaint,
    build_nearby_clusters,
    detect_similar_complaints,
    evaluate_problemchain_patterns,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOADS_DIR = os.path.join(STATIC_DIR, "uploads")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
SECRET_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".session_secret")

os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(UPLOADS_DIR, exist_ok=True)
os.makedirs(TEMPLATES_DIR, exist_ok=True)

init_db()


def _load_or_create_secret() -> bytes:
    """Load persistent HMAC signing key so sessions survive reloads."""
    if os.path.exists(SECRET_FILE):
        with open(SECRET_FILE, "rb") as f:
            key = f.read().strip()
            if len(key) >= 32:
                return key
    key = secrets.token_hex(32).encode("utf-8")
    with open(SECRET_FILE, "wb") as f:
        f.write(key)
    return key


SESSION_SECRET = _load_or_create_secret()
CITIZEN_COOKIE = "sanket_citizen_session"
OFFICER_COOKIE = "sanket_officer_session"
SESSION_TTL_SECONDS = 8 * 3600

# Tracks explicitly logged-out session IDs
REVOKED_SESSION_IDS: set[str] = set()

app = FastAPI(
    title="SANKET Civic Grievance Redressal API",
    description="Role-Based Civic Grievance & Root-Cause Detection System",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Only public unauthenticated pages/assets live under /static
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

EMAIL_REGEX = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
MOBILE_REGEX = re.compile(r"^\d{10}$")
USERNAME_REGEX = re.compile(r"^[a-zA-Z0-9_]{3,30}$")
SPECIAL_CHAR_REGEX = re.compile(r"[@#$%&!]")

ACTIVE_OTPS: Dict[str, Dict[str, Any]] = {}
ACTIVE_PHOTO_DRAFTS: Dict[int, str] = {}
ACTIVE_LOCATION_DRAFTS: Dict[int, Dict[str, Any]] = {}
VALID_ROLES = {"Citizen", "Officer"}

MAX_PHOTO_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB strict limit
ALLOWED_PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_PHOTO_MIMES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
PHOTO_URL_REGEX = re.compile(r"^/static/uploads/evidence_[a-f0-9]{10}\.(jpg|jpeg|png|webp)$")


class LoginRequest(BaseModel):
    identifier: str
    password: str
    username: Optional[str] = ""
    selected_role: str = "Citizen"


class LogoutRequest(BaseModel):
    role: Optional[str] = None


class ForgotPasswordRequest(BaseModel):
    identifier: str
    selected_role: str = "Citizen"


class ResetPasswordRequest(BaseModel):
    identifier: str
    new_password: str
    selected_role: str = "Citizen"


class SendOtpRequest(BaseModel):
    name: str
    username: str
    phone: str
    email: str


class VerifyOtpRequest(BaseModel):
    name: str
    username: str
    phone: str
    email: str
    password: str
    otp: str


class PhotoUploadRequest(BaseModel):
    image_base64: str
    filename: Optional[str] = "evidence.jpg"


class LocationDraftRequest(BaseModel):
    ward: Optional[str] = ""
    landmark: str
    gps_lat: float
    gps_lng: float


class SmartAnalyzeRequest(BaseModel):
    raw_text: str
    ward: Optional[str] = ""
    landmark: Optional[str] = ""
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None
    additional_details: Optional[str] = ""


class ComplaintSubmitRequest(BaseModel):
    raw_text: str
    formal_draft: str
    ward: Optional[str] = ""
    landmark: str
    gps_lat: float
    gps_lng: float
    photo_url: str
    additional_details: Optional[str] = ""
    category: Optional[str] = ""
    severity: Optional[str] = ""
    department: Optional[str] = ""


class AlertInvestigateRequest(BaseModel):
    status: str
    investigation_notes: Optional[str] = ""


class OfficerProgressUpdateRequest(BaseModel):
    status: str
    assigned_worker: Optional[str] = None
    worker_phone: Optional[str] = None
    officer_remarks: Optional[str] = None
    resolution_notes: Optional[str] = None
    work_started_at: Optional[str] = None
    resolution_photo_url: Optional[str] = None


def _sign_session_token(user_id: int, role: str) -> str:
    """Create an HMAC-SHA256 signed token bound to user_id and role."""
    payload = {
        "uid": user_id,
        "role": role,
        "sid": uuid.uuid4().hex,
        "exp": int(time.time()) + SESSION_TTL_SECONDS,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")
    sig = hmac.new(SESSION_SECRET, b64_payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"


def _verify_session_token(token: Optional[str], expected_role: str) -> Optional[Dict[str, Any]]:
    """Verify token signature, expiry, revocation status, and current DB user role."""
    if not token or "." not in token:
        return None
    try:
        b64_payload, provided_sig = token.split(".", 1)
        expected_sig = hmac.new(
            SESSION_SECRET, b64_payload.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(provided_sig, expected_sig):
            return None

        padded = b64_payload + "=" * (-len(b64_payload) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8"))

        if payload.get("sid") in REVOKED_SESSION_IDS:
            return None
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        if payload.get("role") != expected_role:
            return None

        user = get_user_by_id(int(payload["uid"]))
        if not user or user.get("role") != expected_role:
            return None
        return user
    except Exception:
        return None


def _revoke_token(token: Optional[str]) -> None:
    """Mark a session token ID as revoked upon logout."""
    if not token or "." not in token:
        return
    try:
        b64_payload, _ = token.split(".", 1)
        padded = b64_payload + "=" * (-len(b64_payload) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8"))
        sid = payload.get("sid")
        if sid:
            REVOKED_SESSION_IDS.add(sid)
    except Exception:
        pass


def require_citizen(request: Request) -> Dict[str, Any]:
    """FastAPI dependency protecting Citizen-only API routes."""
    token = request.cookies.get(CITIZEN_COOKIE)
    user = _verify_session_token(token, "Citizen")
    if not user:
        raise HTTPException(
            status_code=403,
            detail="Access denied: Citizen authentication required.",
        )
    return user


def require_officer(request: Request) -> Dict[str, Any]:
    """FastAPI dependency protecting Ward Officer-only API routes."""
    token = request.cookies.get(OFFICER_COOKIE)
    user = _verify_session_token(token, "Officer")
    if not user:
        raise HTTPException(
            status_code=403,
            detail="Access denied: Authorized Ward Officer credentials required.",
        )
    return user


def validate_contact_identifier(identifier: str) -> str:
    """Validate that identifier is either a 10-digit mobile number or a valid email."""
    cleaned = identifier.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Email or mobile number is required.")
    if cleaned.isdigit():
        if not MOBILE_REGEX.match(cleaned):
            raise HTTPException(status_code=400, detail="Mobile number must contain exactly 10 digits.")
        return cleaned
    if not EMAIL_REGEX.match(cleaned):
        raise HTTPException(status_code=400, detail="Please enter a valid email address or 10-digit mobile number.")
    return cleaned


def validate_password_policy(password: str) -> None:
    """Enforce password policy used for registration and password reset."""
    if len(password) < 9:
        raise HTTPException(status_code=400, detail="Password must be at least 9 characters long.")
    if not password[0].isupper() or not ("A" <= password[0] <= "Z"):
        raise HTTPException(status_code=400, detail="Password must start with an uppercase letter (A-Z).")
    if not SPECIAL_CHAR_REGEX.search(password):
        raise HTTPException(status_code=400, detail="Password must include at least one special character (@, #, $, %, &, !).")


@app.get("/api/health")
def health_check():
    """Verify FastAPI server and SQLite3 database table readiness."""
    summary = get_table_summary()
    return {
        "status": "ok",
        "database": "sqlite3 (sanket.db)",
        "tables": {item["table"]: item["rows"] for item in summary},
    }


@app.post("/api/login")
def login_user(req: LoginRequest, response: Response):
    """Authenticate user credentials and enforce selected_role matching."""
    if req.selected_role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role selected.")

    cleaned_ident = validate_contact_identifier(req.identifier)
    cleaned_user = (req.username or "").strip()
    if not req.password:
        raise HTTPException(status_code=400, detail="Password is required.")

    user = authenticate_user(cleaned_ident, cleaned_user, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email/mobile number or password.")

    actual_role = user.get("role", "Citizen")
    if actual_role != req.selected_role:
        if req.selected_role == "Citizen":
            raise HTTPException(
                status_code=403,
                detail="This account belongs to a Ward Officer. Please return to Role Selection and choose Ward Officer login.",
            )
        raise HTTPException(
            status_code=403,
            detail="Access denied: Citizen accounts cannot log into the Ward Officer portal.",
        )

    token = _sign_session_token(user["id"], actual_role)
    cookie_name = CITIZEN_COOKIE if actual_role == "Citizen" else OFFICER_COOKIE
    response.set_cookie(
        key=cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=SESSION_TTL_SECONDS,
    )

    redirect_to = "/index.html" if actual_role == "Citizen" else "/officer-dashboard"
    return {
        "status": "success",
        "user": user,
        "redirect_to": redirect_to,
        "message": f"Welcome back, {user['name']}!",
    }


@app.post("/api/logout")
def logout_user(request: Request, response: Response, req: Optional[LogoutRequest] = None):
    """Revoke server session token and clear separate Citizen or Officer cookie."""
    target_role = req.role if req else None
    if target_role in (None, "Citizen"):
        _revoke_token(request.cookies.get(CITIZEN_COOKIE))
        response.delete_cookie(key=CITIZEN_COOKIE, path="/")
    if target_role in (None, "Officer"):
        _revoke_token(request.cookies.get(OFFICER_COOKIE))
        response.delete_cookie(key=OFFICER_COOKIE, path="/")

    return {"status": "success", "message": "Logged out safely.", "redirect_to": "/"}


@app.post("/api/forgot-password")
def request_password_reset(req: ForgotPasswordRequest):
    """Verify registered email/mobile matches the selected login portal's role."""
    if req.selected_role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="Invalid portal role.")

    cleaned_ident = validate_contact_identifier(req.identifier)
    user = get_user_by_contact(cleaned_ident)
    if not user:
        raise HTTPException(status_code=404, detail="No registered SANKET account found with this email or mobile number.")

    if user.get("role") != req.selected_role:
        raise HTTPException(
            status_code=403,
            detail=f"This contact is not registered as a {req.selected_role} account.",
        )

    return {
        "status": "success",
        "message": f"Account verified for {user['username']}. Please set a new password below.",
        "username": user["username"],
    }


@app.post("/api/reset-password")
def reset_user_password(req: ResetPasswordRequest):
    """Validate new password policy and update SQLite3 password for matching role."""
    if req.selected_role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="Invalid portal role.")

    cleaned_ident = validate_contact_identifier(req.identifier)
    validate_password_policy(req.new_password)

    user = get_user_by_contact(cleaned_ident)
    if not user:
        raise HTTPException(status_code=404, detail="No registered SANKET account found.")
    if user.get("role") != req.selected_role:
        raise HTTPException(status_code=403, detail="Role mismatch during password reset.")

    if not update_user_password(user["id"], req.new_password):
        raise HTTPException(status_code=500, detail="Unable to update password. Please try again.")

    return {
        "status": "success",
        "message": "Your password has been reset successfully. Please login with your new password.",
    }


def validate_registration_fields(name: str, username: str, phone: str, email: str) -> tuple[str, str, str, str]:
    """Validate and normalize registration profile fields before OTP send or verification."""
    clean_name = name.strip()
    clean_username = username.strip()
    clean_phone = phone.strip()
    clean_email = email.strip().lower()

    if len(clean_name) < 2:
        raise HTTPException(status_code=400, detail="Full name must be at least 2 characters.")
    if not USERNAME_REGEX.match(clean_username):
        raise HTTPException(
            status_code=400,
            detail="Username must be 3-30 characters using only letters, numbers, or underscore (_).",
        )
    if not MOBILE_REGEX.match(clean_phone):
        raise HTTPException(status_code=400, detail="Mobile number must contain exactly 10 digits.")
    if not EMAIL_REGEX.match(clean_email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    return clean_name, clean_username, clean_phone, clean_email


@app.post("/api/send-otp")
def send_otp(req: SendOtpRequest):
    """Validate Citizen registration details, check conflicts, and issue 6-digit OTP."""
    _, clean_username, clean_phone, clean_email = validate_registration_fields(
        req.name, req.username, req.phone, req.email
    )
    conflict = find_registration_conflict(clean_username, clean_email, clean_phone)
    if conflict:
        raise HTTPException(status_code=400, detail=conflict)

    code = f"{random.randint(100000, 999999)}"
    ACTIVE_OTPS[clean_phone] = {
        "otp": code,
        "expires_at": time.time() + 600,
    }
    return {
        "status": "success",
        "phone": clean_phone,
        "otp": code,
        "expires_in_seconds": 600,
        "message": f"6-digit verification OTP sent to +91 {clean_phone}.",
    }


@app.post("/api/verify-otp")
def verify_otp_and_register(req: VerifyOtpRequest):
    """Verify mobile OTP, enforce password policy, and create Citizen account."""
    clean_name, clean_username, clean_phone, clean_email = validate_registration_fields(
        req.name, req.username, req.phone, req.email
    )
    validate_password_policy(req.password)

    entered_otp = req.otp.strip()
    if not re.match(r"^\d{6}$", entered_otp):
        raise HTTPException(status_code=400, detail="Please enter a valid 6-digit OTP.")

    stored = ACTIVE_OTPS.get(clean_phone)
    if not stored:
        raise HTTPException(status_code=400, detail="No active OTP found for this mobile number. Tap Resend OTP.")
    if time.time() > stored["expires_at"]:
        ACTIVE_OTPS.pop(clean_phone, None)
        raise HTTPException(status_code=400, detail="OTP has expired. Please tap Resend OTP.")
    if stored["otp"] != entered_otp:
        raise HTTPException(status_code=400, detail="Incorrect OTP code. Please check the SMS and try again.")

    conflict = find_registration_conflict(clean_username, clean_email, clean_phone)
    if conflict:
        raise HTTPException(status_code=400, detail=conflict)

    # Public registration always enforces Citizen role on the backend
    user = create_user(
        username=clean_username,
        name=clean_name,
        email=clean_email,
        password=req.password,
        phone=clean_phone,
        role="Citizen",
        department="None",
    )
    ACTIVE_OTPS.pop(clean_phone, None)

    return {
        "status": "success",
        "user": user,
        "message": "Mobile number verified and Citizen account created successfully!",
    }


# --- PROTECTED ROLE-BASED API ENDPOINTS ---
@app.get("/api/citizen/me")
def get_citizen_profile(citizen: Dict[str, Any] = Depends(require_citizen)):
    """Return currently authenticated Citizen profile."""
    return {"status": "success", "user": citizen}


@app.get("/api/citizen/summary")
def get_citizen_summary(citizen: Dict[str, Any] = Depends(require_citizen)):
    """Return dynamic SQLite3 complaint & alert summary for authenticated Citizen."""
    summary = get_citizen_dashboard_summary(citizen["email"])
    return {
        "status": "success",
        "user": citizen,
        "summary": summary,
    }


def _detect_image_extension(img_bytes: bytes) -> Optional[str]:
    """Validate real image magic bytes (JPG, PNG, WEBP) independent of filename."""
    if len(img_bytes) < 12:
        return None
    if img_bytes[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if img_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if img_bytes[:4] == b"RIFF" and img_bytes[8:12] == b"WEBP":
        return ".webp"
    return None


def is_valid_uploaded_photo_url(photo_url: Optional[str]) -> bool:
    """Verify that a submitted photo reference exists on disk inside static/uploads."""
    if not photo_url:
        return False
    cleaned = photo_url.strip()
    if not re.match(r"^/static/uploads/(?:evidence|resolution)_[a-f0-9]+\.(?:jpg|jpeg|png|webp)$", cleaned):
        return False
    filename = os.path.basename(cleaned)
    return os.path.isfile(os.path.join(UPLOADS_DIR, filename))


def _store_validated_base64_photo(req: PhotoUploadRequest, prefix: str = "evidence") -> Dict[str, Any]:
    """Validate Base64 MIME/size/magic-bytes and write image file inside static/uploads."""
    raw_input = (req.image_base64 or "").strip()
    if not raw_input:
        raise HTTPException(
            status_code=400,
            detail="Photo evidence is required. Please upload a photograph to continue.",
        )

    raw_b64 = raw_input
    if "," in raw_input:
        header, raw_b64 = raw_input.split(",", 1)
        if not header.lower().startswith("data:") or ";base64" not in header.lower():
            raise HTTPException(status_code=400, detail="Invalid image encoding header.")
        mime_type = header[5:].split(";", 1)[0].strip().lower()
        if mime_type not in ALLOWED_PHOTO_MIMES:
            raise HTTPException(
                status_code=400,
                detail="Invalid image format. Only JPG, JPEG, PNG, and WEBP files are allowed.",
            )

    req_ext = os.path.splitext((req.filename or "evidence.jpg").strip())[1].lower()
    if req_ext and req_ext not in ALLOWED_PHOTO_EXTS:
        raise HTTPException(
            status_code=400,
            detail="Invalid file extension. Only JPG, JPEG, PNG, and WEBP photographs are accepted.",
        )

    try:
        img_bytes = base64.b64decode(raw_b64, validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid Base64 image data.")

    if len(img_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded photograph file is empty.")
    if len(img_bytes) > MAX_PHOTO_SIZE_BYTES:
        raise HTTPException(
            status_code=400,
            detail="Image size exceeds the 5 MB maximum limit. Please choose a smaller photograph.",
        )

    detected_ext = _detect_image_extension(img_bytes)
    if not detected_ext:
        raise HTTPException(
            status_code=400,
            detail="Invalid or corrupted image file. Only valid JPG, JPEG, PNG, and WEBP images are accepted.",
        )

    final_ext = req_ext if (detected_ext == ".jpg" and req_ext == ".jpeg") else detected_ext
    filename = f"{prefix}_{uuid.uuid4().hex[:10]}{final_ext}"
    dest_path = os.path.join(UPLOADS_DIR, filename)

    with open(dest_path, "wb") as f:
        f.write(img_bytes)

    return {
        "url": f"/static/uploads/{filename}",
        "filename": filename,
        "status": "success",
        "size_bytes": len(img_bytes),
        "message": "Photo uploaded successfully!",
    }


@app.post("/api/upload-photo")
def upload_evidence_base64(
    req: PhotoUploadRequest,
    citizen: Dict[str, Any] = Depends(require_citizen),
):
    """Validate and store mandatory Base64 evidence photograph for authenticated Citizen."""
    stored = _store_validated_base64_photo(req, prefix="evidence")
    ACTIVE_PHOTO_DRAFTS[citizen["id"]] = stored["url"]
    return stored


@app.post("/api/officer/upload-resolution-photo")
def upload_officer_resolution_photo(
    req: PhotoUploadRequest,
    officer: Dict[str, Any] = Depends(require_officer),
):
    """Validate and store Base64 resolution evidence photo uploaded by an authorized Officer."""
    return _store_validated_base64_photo(req, prefix="resolution")


@app.delete("/api/upload-photo")
def remove_uploaded_photo_draft(citizen: Dict[str, Any] = Depends(require_citizen)):
    """Clear Citizen's pending draft photo so mandatory photo check resets cleanly."""
    previous_url = ACTIVE_PHOTO_DRAFTS.pop(citizen["id"], None)
    if previous_url and is_valid_uploaded_photo_url(previous_url):
        try:
            os.remove(os.path.join(UPLOADS_DIR, os.path.basename(previous_url)))
        except OSError:
            pass
    return {"status": "success", "message": "Photo removed."}


@app.get("/api/citizen/photo-status")
def get_citizen_photo_status(citizen: Dict[str, Any] = Depends(require_citizen)):
    """Check whether authenticated Citizen currently has a valid uploaded draft photo."""
    photo_url = ACTIVE_PHOTO_DRAFTS.get(citizen["id"])
    valid = is_valid_uploaded_photo_url(photo_url)
    if not valid:
        ACTIVE_PHOTO_DRAFTS.pop(citizen["id"], None)
        photo_url = None
    return {"has_photo": valid, "photo_url": photo_url}


@app.post("/api/citizen/location-draft")
def confirm_citizen_location_draft(
    req: LocationDraftRequest,
    citizen: Dict[str, Any] = Depends(require_citizen),
):
    """Validate and store Citizen's confirmed Step 3 location associated with their session."""
    photo_url = ACTIVE_PHOTO_DRAFTS.get(citizen["id"])
    if not is_valid_uploaded_photo_url(photo_url):
        raise HTTPException(
            status_code=400,
            detail="Photo evidence is required before confirming location.",
        )

    clean_ward = (req.ward or "").strip() or "Municipal Area"
    clean_landmark = req.landmark.strip()
    if len(clean_ward) > 100:
        raise HTTPException(status_code=400, detail="Ward name is too long.")
    if len(clean_landmark) < 3 or len(clean_landmark) > 300:
        raise HTTPException(
            status_code=400,
            detail="Please provide a clear landmark or street address (at least 3 characters).",
        )
    if not (-90.0 <= req.gps_lat <= 90.0) or not (-180.0 <= req.gps_lng <= 180.0):
        raise HTTPException(status_code=400, detail="Invalid GPS latitude or longitude coordinates.")
    if abs(req.gps_lat) < 0.0001 and abs(req.gps_lng) < 0.0001:
        raise HTTPException(status_code=400, detail="Please mark a valid problem location on the map.")

    confirmed = {
        "ward": clean_ward,
        "landmark": clean_landmark,
        "gps_lat": round(float(req.gps_lat), 6),
        "gps_lng": round(float(req.gps_lng), 6),
        "confirmed": True,
        "confirmed_at": int(time.time()),
    }
    ACTIVE_LOCATION_DRAFTS[citizen["id"]] = confirmed
    return {
        "status": "success",
        "location": confirmed,
        "message": "Location confirmed successfully!",
    }


@app.get("/api/citizen/location-draft")
def get_citizen_location_draft(citizen: Dict[str, Any] = Depends(require_citizen)):
    """Fetch Citizen's confirmed Step 3 location draft if present."""
    loc = ACTIVE_LOCATION_DRAFTS.get(citizen["id"])
    return {"has_location": bool(loc and loc.get("confirmed")), "location": loc}


@app.delete("/api/citizen/location-draft")
def clear_citizen_location_draft(citizen: Dict[str, Any] = Depends(require_citizen)):
    """Reset Citizen's location confirmation status when location is modified."""
    ACTIVE_LOCATION_DRAFTS.pop(citizen["id"], None)
    return {"status": "success", "message": "Location confirmation cleared."}


@app.get("/api/citizen/approx-location")
def get_network_approx_location(citizen: Dict[str, Any] = Depends(require_citizen)):
    """Fallback approximate city coordinates when browser GPS is blocked on non-HTTPS Wi-Fi."""
    try:
        resp = http_requests.get("https://ipapi.co/json/", timeout=4)
        if resp.ok:
            data = resp.json()
            lat = float(data.get("latitude", 0) or 0)
            lng = float(data.get("longitude", 0) or 0)
            if abs(lat) > 0.0001 or abs(lng) > 0.0001:
                return {
                    "status": "success",
                    "gps_lat": round(lat, 6),
                    "gps_lng": round(lng, 6),
                    "city": data.get("city") or "",
                    "region": data.get("region") or "",
                }
    except Exception:
        pass
    return {"status": "unavailable", "message": "Network approximate location unavailable."}


@app.get("/api/citizen/geocode")
def geocode_citizen_landmark(q: str, citizen: Dict[str, Any] = Depends(require_citizen)):
    """Look up coordinates for a street or landmark using OpenStreetMap Nominatim."""
    query = q.strip()
    if len(query) < 3:
        raise HTTPException(status_code=400, detail="Enter at least 3 characters to search on map.")
    try:
        resp = http_requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"format": "json", "limit": 1, "q": query},
            headers={"User-Agent": "SANKET-CivicApp/2.0"},
            timeout=5,
        )
        if resp.ok and resp.json():
            hit = resp.json()[0]
            return {
                "status": "success",
                "gps_lat": round(float(hit["lat"]), 6),
                "gps_lng": round(float(hit["lon"]), 6),
                "display_name": hit.get("display_name") or query,
            }
    except Exception:
        pass
    raise HTTPException(status_code=404, detail="Could not find that address automatically. Please tap on the map to place the pin.")


@app.post("/api/smart-analyze")
def run_smart_analyze(
    req: SmartAnalyzeRequest,
    citizen: Dict[str, Any] = Depends(require_citizen),
):
    """Run rule-based NLP classification, severity assessment, missing-info check, and petition drafting."""
    clean_text = req.raw_text.strip()
    if len(clean_text) < 20 or len(clean_text) > 1000:
        raise HTTPException(
            status_code=400,
            detail="Problem description must be between 20 and 1000 characters.",
        )

    loc_draft = ACTIVE_LOCATION_DRAFTS.get(citizen["id"]) or {}
    ward = (req.ward or loc_draft.get("ward") or "").strip()
    landmark = (req.landmark or loc_draft.get("landmark") or "").strip()
    gps_lat = req.gps_lat if req.gps_lat is not None else loc_draft.get("gps_lat")
    gps_lng = req.gps_lng if req.gps_lng is not None else loc_draft.get("gps_lng")

    return analyze_complaint(
        raw_text=clean_text,
        citizen_name=citizen["name"],
        citizen_phone=citizen["phone"],
        ward=ward,
        landmark=landmark,
        gps_lat=gps_lat,
        gps_lng=gps_lng,
        additional_details=req.additional_details or "",
    )


@app.post("/api/submit-complaint")
def submit_complaint(
    req: ComplaintSubmitRequest,
    citizen: Dict[str, Any] = Depends(require_citizen),
):
    """Validate all 4 steps on backend, enforce authoritative NLP routing, and register complaint."""
    clean_text = req.raw_text.strip()
    if len(clean_text) < 20 or len(clean_text) > 1000:
        raise HTTPException(status_code=400, detail="Problem description must be between 20 and 1000 characters.")

    # Enforce mandatory Step 2 photo evidence
    active_photo = ACTIVE_PHOTO_DRAFTS.get(citizen["id"])
    if not is_valid_uploaded_photo_url(req.photo_url) or req.photo_url.strip() != active_photo:
        raise HTTPException(
            status_code=400,
            detail="Photo evidence is required. Please upload a valid photograph in Step 2.",
        )

    # Enforce mandatory Step 3 confirmed location
    loc_draft = ACTIVE_LOCATION_DRAFTS.get(citizen["id"])
    if not loc_draft or not loc_draft.get("confirmed"):
        raise HTTPException(
            status_code=400,
            detail="Confirmed location details are required. Please confirm your location in Step 3.",
        )

    clean_ward = (req.ward or "").strip() or (loc_draft.get("ward") or "Municipal Area")
    clean_landmark = req.landmark.strip()
    if len(clean_landmark) < 3:
        raise HTTPException(status_code=400, detail="Landmark or street address details are required.")
    if not (-90.0 <= req.gps_lat <= 90.0) or not (-180.0 <= req.gps_lng <= 180.0) or (
        abs(req.gps_lat) < 0.0001 and abs(req.gps_lng) < 0.0001
    ):
        raise HTTPException(status_code=400, detail="Valid map coordinates are required.")

    # Authoritative server-side NLP classification & routing (cannot be spoofed via browser)
    analysis = analyze_complaint(
        raw_text=clean_text,
        citizen_name=citizen["name"],
        citizen_phone=citizen["phone"],
        ward=clean_ward,
        landmark=clean_landmark,
        gps_lat=req.gps_lat,
        gps_lng=req.gps_lng,
        additional_details=req.additional_details or "",
    )

    if analysis["missing_info_required"]:
        raise HTTPException(
            status_code=400,
            detail=analysis["missing_prompt"] or "Additional required information is missing.",
        )

    # Protect against duplicate complaint creation
    dup = find_recent_duplicate_complaint(citizen["email"], clean_text, clean_ward)
    if dup:
        raise HTTPException(
            status_code=409,
            detail=f"This complaint has already been registered ({dup['ticket_number']}).",
        )

    petition_text = req.formal_draft.strip() or analysis["formal_draft"]
    if len(petition_text) < 20:
        petition_text = analysis["formal_draft"]

    cluster_id = f"CLUST-{re.sub(r'[^a-zA-Z0-9]', '', clean_ward)}-{re.sub(r'[^a-zA-Z0-9]', '', analysis['category'])}"

    complaint = insert_complaint(
        citizen_name=citizen["name"],
        citizen_email=citizen["email"],
        citizen_phone=citizen["phone"],
        raw_text=clean_text,
        formal_draft=petition_text,
        category=analysis["category"],
        severity=analysis["severity"],
        ward=clean_ward,
        landmark=clean_landmark,
        gps_lat=req.gps_lat,
        gps_lng=req.gps_lng,
        photo_url=active_photo,
        department=analysis["department"],
        cluster_id=cluster_id,
    )

    # Clear active draft guards once registered cleanly
    ACTIVE_PHOTO_DRAFTS.pop(citizen["id"], None)
    ACTIVE_LOCATION_DRAFTS.pop(citizen["id"], None)

    # Detect similar complaints & cross-department ProblemChain root-cause patterns
    all_complaints = get_all_complaints()
    similar_matches = detect_similar_complaints(complaint, all_complaints)
    if similar_matches:
        save_complaint_similarity_links(complaint["id"], similar_matches)

    pc_alerts = evaluate_problemchain_patterns(all_complaints)
    for alert in pc_alerts:
        save_or_update_problemchain_alert(
            ward=alert["ward"],
            primary_category=alert["primary_category"],
            secondary_category=alert["secondary_category"],
            root_cause_title=alert["root_cause_title"],
            explanation=alert["explanation"],
            recommended_action=alert["recommended_action"],
            related_tickets=alert["related_tickets"],
            severity=alert["severity"],
            confidence=alert["confidence"],
            flow_chain=alert["flow_chain"],
        )

    similar_summary = _build_citizen_similar_summary(
        matches=similar_matches,
        category=complaint["category"],
        ward=complaint["ward"],
    )

    return {
        "status": "success",
        "complaint": complaint,
        "ticket_number": complaint["ticket_number"],
        "department": complaint["department"],
        "division": analysis["division"],
        "jurisdiction_code": analysis["jurisdiction_code"],
        "complaint_status": complaint["status"],
        "similar_issues_summary": similar_summary,
        "message": "Your complaint has been successfully registered!",
    }


def _build_citizen_similar_summary(
    matches: List[Dict[str, Any]],
    category: str,
    ward: str,
) -> Dict[str, Any]:
    """Build privacy-safe aggregate nearby issue summary for Citizens (zero PII or internal alerts)."""
    count = len(matches)
    being_addressed = any(
        m.get("status") in ("Seen", "Under Review", "Work in Progress", "Resolved", "Closed")
        for m in matches
    )
    if count > 0:
        msg = (
            f"Several citizens ({count} nearby report{'s' if count > 1 else ''}) have reported "
            f"similar {category.lower()} issues in {ward}. Your complaint will help authorities "
            "understand the extent of the problem."
        )
    else:
        msg = f"No other similar {category.lower()} reports were found nearby in {ward} yet."

    return {
        "count": count,
        "category": category,
        "ward": ward,
        "being_addressed": being_addressed,
        "message": msg,
    }


@app.post("/api/citizen/nearby-similar")
def check_citizen_nearby_similar(
    req: SmartAnalyzeRequest,
    citizen: Dict[str, Any] = Depends(require_citizen),
):
    """Privacy-safe preview of similar issues in Citizen's area without exposing other users' data."""
    clean_text = req.raw_text.strip()
    if len(clean_text) < 20:
        raise HTTPException(status_code=400, detail="Description must be at least 20 characters.")

    loc_draft = ACTIVE_LOCATION_DRAFTS.get(citizen["id"]) or {}
    ward = (req.ward or loc_draft.get("ward") or "").strip()
    landmark = (req.landmark or loc_draft.get("landmark") or "").strip()
    gps_lat = req.gps_lat if req.gps_lat is not None else loc_draft.get("gps_lat")
    gps_lng = req.gps_lng if req.gps_lng is not None else loc_draft.get("gps_lng")

    analysis = analyze_complaint(
        raw_text=clean_text,
        citizen_name=citizen["name"],
        citizen_phone=citizen["phone"],
        ward=ward,
        landmark=landmark,
        gps_lat=gps_lat,
        gps_lng=gps_lng,
        additional_details=req.additional_details or "",
    )
    candidate = {
        "id": None,
        "category": analysis["category"],
        "ward": ward,
        "landmark": landmark,
        "gps_lat": gps_lat,
        "gps_lng": gps_lng,
        "raw_text": clean_text,
    }
    matches = detect_similar_complaints(candidate, get_all_complaints())
    return {
        "status": "success",
        "summary": _build_citizen_similar_summary(matches, analysis["category"], ward or "your area"),
    }


def _officer_matches_department(officer_dept: str, target_dept: str) -> bool:
    if not officer_dept or officer_dept == "All":
        return True
    aliases = DEPARTMENT_ALIASES.get(officer_dept, [officer_dept])
    return any(a.lower() in (target_dept or "").lower() for a in aliases)


def _sanitize_complaint_for_cluster(c: Dict[str, Any]) -> Dict[str, Any]:
    """Return complaint metadata needed for officer similarity & cluster tables."""
    return {
        "id": c.get("id"),
        "ticket_number": c.get("ticket_number"),
        "category": c.get("category"),
        "department": c.get("department"),
        "ward": c.get("ward"),
        "landmark": c.get("landmark"),
        "severity": c.get("severity"),
        "status": c.get("status"),
        "raw_text": c.get("raw_text"),
        "created_at": c.get("created_at"),
    }


@app.get("/api/officer/dashboard-data")
def get_officer_dashboard_data(officer: Dict[str, Any] = Depends(require_officer)):
    """Protected Ward Officer endpoint strictly blocked from Citizen access."""
    department = officer.get("department", "All")
    complaints = get_complaints_for_department(department)
    for c in complaints:
        c["sla_status"] = compute_complaint_sla_status(c)
    alerts = get_problemchain_alerts(department)
    return {
        "status": "success",
        "officer": officer,
        "department": department,
        "complaints": complaints,
        "total_assigned": len(complaints),
        "problemchain_count": len(alerts),
        "lifecycle_stages": COMPLAINT_LIFECYCLE_STAGES,
    }


def _sanitize_citizen_complaint_view(c: Dict[str, Any]) -> Dict[str, Any]:
    """Return Citizen-safe view of their own complaint without internal admin IDs."""
    return {
        "id": c.get("id"),
        "ticket_number": c.get("ticket_number"),
        "raw_text": c.get("raw_text"),
        "formal_draft": c.get("formal_draft"),
        "category": c.get("category"),
        "severity": c.get("severity"),
        "ward": c.get("ward"),
        "landmark": c.get("landmark"),
        "gps_lat": c.get("gps_lat"),
        "gps_lng": c.get("gps_lng"),
        "photo_url": c.get("photo_url"),
        "department": c.get("department"),
        "status": c.get("status"),
        "seen_at": c.get("seen_at"),
        "seen_by_officer_name": c.get("seen_by_officer_name") or "",
        "seen_by_department": c.get("seen_by_department") or "",
        "assigned_worker": c.get("assigned_worker") or "",
        "worker_phone": c.get("worker_phone") or "",
        "officer_remarks": c.get("officer_remarks") or "",
        "resolution_notes": c.get("resolution_notes") or "",
        "resolution_photo_url": c.get("resolution_photo_url") or "",
        "work_started_at": c.get("work_started_at") or "",
        "resolved_at": c.get("resolved_at") or "",
        "closed_at": c.get("closed_at") or "",
        "created_at": c.get("created_at") or "",
        "updated_at": c.get("updated_at") or "",
        "sla_status": c.get("sla_status") or compute_complaint_sla_status(c),
        "timeline": c.get("timeline") or build_nine_stage_timeline(c),
    }


@app.get("/api/citizen/complaints")
def list_citizen_complaints(
    q: Optional[str] = "",
    citizen: Dict[str, Any] = Depends(require_citizen),
):
    """Return all complaints filed by the authenticated Citizen with 9-stage progress tracker."""
    rows = get_citizen_complaints(citizen["email"], search_query=q or "")
    sanitized = [_sanitize_citizen_complaint_view(r) for r in rows]
    return {
        "status": "success",
        "lifecycle_stages": COMPLAINT_LIFECYCLE_STAGES,
        "complaints": sanitized,
        "total": len(sanitized),
        "server_time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


@app.get("/api/citizen/complaints/{ticket_or_id}")
def get_citizen_complaint_detail(
    ticket_or_id: str,
    citizen: Dict[str, Any] = Depends(require_citizen),
):
    """Fetch a single Citizen complaint by ID or ticket_number, verifying strict ownership."""
    raw_ref = ticket_or_id.strip()
    complaint = get_complaint_by_id(int(raw_ref)) if raw_ref.isdigit() else get_complaint_by_ticket(raw_ref)
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    if (complaint.get("citizen_email") or "").strip().lower() != citizen["email"].strip().lower():
        raise HTTPException(status_code=403, detail="Access denied. You can only track your own complaints.")

    history = [
        h for h in get_complaint_history(int(complaint["id"]))
        if h.get("event_type") in ("stage_change", "progress_update")
    ]
    complaint["timeline"] = build_nine_stage_timeline(complaint, history)
    complaint["sla_status"] = compute_complaint_sla_status(complaint)
    return {
        "status": "success",
        "lifecycle_stages": COMPLAINT_LIFECYCLE_STAGES,
        "complaint": _sanitize_citizen_complaint_view(complaint),
        "history": history,
        "server_time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


class NotificationReadRequest(BaseModel):
    notification_id: Optional[int] = None


@app.get("/api/citizen/notifications")
def list_citizen_notifications(citizen: Dict[str, Any] = Depends(require_citizen)):
    """Return alerts and SEEN/status notifications owned by the authenticated Citizen."""
    items = get_citizen_notifications(citizen["email"])
    unread_count = sum(1 for item in items if not item.get("is_read"))
    return {
        "status": "success",
        "notifications": items,
        "unread_count": unread_count,
    }


@app.post("/api/citizen/notifications/read")
def mark_citizen_notifications_read(
    req: NotificationReadRequest,
    citizen: Dict[str, Any] = Depends(require_citizen),
):
    """Mark one or all notifications as read for the authenticated Citizen."""
    updated = mark_notifications_read(citizen["email"], req.notification_id)
    return {
        "status": "success",
        "marked_count": updated,
    }


@app.get("/api/officer/complaints/{complaint_id}")
@app.post("/api/mark-seen/{complaint_id}")
def open_officer_complaint_and_mark_seen(
    complaint_id: int,
    officer: Dict[str, Any] = Depends(require_officer),
):
    """
    Open complaint details for an authorized officer and automatically mark SEEN
    on first inspection (recording officer ID, department, and immutable timestamp).
    """
    existing = get_complaint_by_id(complaint_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    department = officer.get("department", "All")
    if not _officer_matches_department(department, existing.get("department", "")):
        raise HTTPException(status_code=403, detail="This complaint belongs to another department.")

    result = mark_complaint_seen(complaint_id, officer)
    if not result:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    return {
        "status": "success",
        "newly_marked_seen": result["newly_marked_seen"],
        "complaint": result["complaint"],
        "timeline": result["complaint"]["timeline"],
        "history": result["history"],
        "lifecycle_stages": COMPLAINT_LIFECYCLE_STAGES,
    }


@app.post("/api/officer/complaints/{complaint_id}/update")
def officer_update_complaint_progress(
    complaint_id: int,
    req: OfficerProgressUpdateRequest,
    officer: Dict[str, Any] = Depends(require_officer),
):
    """Allow authorized department officers to update status, worker assignment, and resolution proof."""
    existing = get_complaint_by_id(complaint_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    department = officer.get("department", "All")
    if not _officer_matches_department(department, existing.get("department", "")):
        raise HTTPException(status_code=403, detail="Cannot update complaints outside your assigned department.")

    if req.status not in OFFICER_UPDATABLE_STAGES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid officer status. Allowed stages: {', '.join(OFFICER_UPDATABLE_STAGES)}.",
        )

    if req.worker_phone and req.worker_phone.strip() and not MOBILE_REGEX.match(req.worker_phone.strip()):
        raise HTTPException(status_code=400, detail="Worker phone number must be a valid 10-digit number.")

    if req.resolution_photo_url and req.resolution_photo_url.strip():
        if not is_valid_uploaded_photo_url(req.resolution_photo_url):
            raise HTTPException(status_code=400, detail="Invalid resolution evidence photo reference.")

    result = update_complaint_progress(
        complaint_id=complaint_id,
        officer=officer,
        status=req.status,
        assigned_worker=req.assigned_worker,
        worker_phone=req.worker_phone,
        officer_remarks=req.officer_remarks,
        resolution_notes=req.resolution_notes,
        work_started_at=req.work_started_at,
        resolution_photo_url=req.resolution_photo_url,
    )
    return {
        "status": "success",
        "changed": result["changed"],
        "complaint": result["complaint"],
        "timeline": result["complaint"]["timeline"],
        "history": result["history"],
        "message": (
            f"Complaint {result['complaint']['ticket_number']} updated to '{result['complaint']['status']}'."
            if result["changed"]
            else "No changes detected; existing progress record preserved."
        ),
    }


@app.get("/api/officer/intelligence")
def get_officer_intelligence(officer: Dict[str, Any] = Depends(require_officer)):
    """Return Similar Complaints, Geographical Clusters, and ProblemChain Alerts for Ward Officers."""
    department = officer.get("department", "All")
    all_complaints = get_all_complaints()

    # Sync ProblemChain detections across SQLite records cleanly
    detected = evaluate_problemchain_patterns(all_complaints)
    for alert in detected:
        save_or_update_problemchain_alert(
            ward=alert["ward"],
            primary_category=alert["primary_category"],
            secondary_category=alert["secondary_category"],
            root_cause_title=alert["root_cause_title"],
            explanation=alert["explanation"],
            recommended_action=alert["recommended_action"],
            related_tickets=alert["related_tickets"],
            severity=alert["severity"],
            confidence=alert["confidence"],
            flow_chain=alert["flow_chain"],
        )

    dept_complaints = get_complaints_for_department(department)
    all_clusters = build_nearby_clusters(all_complaints, CLUSTER_DISTANCE_THRESHOLD_KM)
    dept_clusters = [
        cl for cl in all_clusters if _officer_matches_department(department, cl.get("department", ""))
    ]

    similar_entries = []
    for c in dept_complaints:
        matches = detect_similar_complaints(c, all_complaints, CLUSTER_DISTANCE_THRESHOLD_KM)
        if matches:
            similar_entries.append({
                "complaint_id": c.get("id"),
                "ticket_number": c.get("ticket_number"),
                "category": c.get("category"),
                "ward": c.get("ward"),
                "landmark": c.get("landmark"),
                "created_at": c.get("created_at"),
                "status": c.get("status"),
                "related_count": len(matches),
                "related_complaints": matches,
            })

    saved_alerts = get_problemchain_alerts(department)
    for al in saved_alerts:
        ticket_list = [t.strip() for t in (al.get("related_tickets") or "").split(",") if t.strip()]
        linked_rows = get_complaints_by_tickets(ticket_list)
        al["related_complaints_list"] = [_sanitize_complaint_for_cluster(r) for r in linked_rows]

    return {
        "status": "success",
        "department": department,
        "distance_threshold_km": CLUSTER_DISTANCE_THRESHOLD_KM,
        "clusters": dept_clusters,
        "similar_complaints": similar_entries,
        "problemchain_alerts": saved_alerts,
    }


@app.get("/api/officer/problemchain/{alert_id}/complaints")
def get_problemchain_related_complaints(
    alert_id: int,
    officer: Dict[str, Any] = Depends(require_officer),
):
    """Return complaints connected to a specific ProblemChain alert."""
    alert = get_problemchain_alert_by_id(alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="ProblemChain alert not found.")

    department = officer.get("department", "All")
    if not (
        _officer_matches_department(department, alert.get("primary_category", ""))
        or _officer_matches_department(department, alert.get("secondary_category", ""))
    ):
        raise HTTPException(status_code=403, detail="Alert is outside your assigned department.")

    ticket_list = [t.strip() for t in (alert.get("related_tickets") or "").split(",") if t.strip()]
    linked_rows = get_complaints_by_tickets(ticket_list)
    return {
        "status": "success",
        "alert": alert,
        "complaints": [_sanitize_complaint_for_cluster(r) for r in linked_rows],
    }


@app.post("/api/officer/problemchain/{alert_id}/investigate")
def investigate_problemchain_alert(
    alert_id: int,
    req: AlertInvestigateRequest,
    officer: Dict[str, Any] = Depends(require_officer),
):
    """Update investigation status and notes on a ProblemChain root-cause alert."""
    allowed_statuses = {"Open", "Under Investigation", "Resolved"}
    if req.status not in allowed_statuses:
        raise HTTPException(
            status_code=400,
            detail="Invalid status. Allowed values: Open, Under Investigation, Resolved.",
        )

    existing = get_problemchain_alert_by_id(alert_id)
    if not existing:
        raise HTTPException(status_code=404, detail="ProblemChain alert not found.")

    department = officer.get("department", "All")
    if not (
        _officer_matches_department(department, existing.get("primary_category", ""))
        or _officer_matches_department(department, existing.get("secondary_category", ""))
    ):
        raise HTTPException(status_code=403, detail="Alert is outside your assigned department.")

    updated = update_problemchain_investigation(
        alert_id=alert_id,
        status=req.status,
        investigation_notes=req.investigation_notes or "",
    )
    return {
        "status": "success",
        "alert": updated,
        "message": f"Root-cause alert #{alert_id} updated to '{req.status}'.",
    }


# --- PAGE ROUTES ---
@app.get("/")
@app.get("/role-select")
@app.get("/role-select.html")
def serve_role_selection():
    """Serve the initial SANKET Role Selection screen."""
    return FileResponse(os.path.join(STATIC_DIR, "role-select.html"))


@app.get("/login")
@app.get("/login.html")
def serve_citizen_login():
    """Serve the Citizen-only login page."""
    return FileResponse(os.path.join(STATIC_DIR, "login.html"))


@app.get("/officer-login")
@app.get("/officer-login.html")
def serve_officer_login():
    """Serve the separate Ward Officer-only login page."""
    return FileResponse(os.path.join(STATIC_DIR, "officer-login.html"))


@app.get("/register")
@app.get("/register.html")
def serve_register():
    """Serve the Citizen registration & mobile OTP verification page (no role selector)."""
    return FileResponse(os.path.join(STATIC_DIR, "register.html"))


@app.get("/index.html")
@app.get("/citizen-home")
@app.get("/citizen-dashboard")
@app.get("/citizen-dashboard.html")
def serve_citizen_home(request: Request):
    """Protected Citizen Home Page (index.html) strictly for authenticated Citizens."""
    citizen = _verify_session_token(request.cookies.get(CITIZEN_COOKIE), "Citizen")
    if citizen:
        return FileResponse(os.path.join(TEMPLATES_DIR, "index.html"))

    # If a Ward Officer attempts to access Citizen Home, redirect to Officer Dashboard
    officer = _verify_session_token(request.cookies.get(OFFICER_COOKIE), "Officer")
    if officer:
        return RedirectResponse(url="/officer-dashboard", status_code=302)

    # Unauthenticated user redirected to Citizen login
    return RedirectResponse(url="/login", status_code=302)


@app.get("/file-complaint")
@app.get("/file-complaint.html")
@app.get("/file_complaint")
@app.get("/file_complaint.html")
def serve_file_complaint_step1(request: Request):
    """Protected Citizen complaint filing page (Step 1: Problem Input)."""
    citizen = _verify_session_token(request.cookies.get(CITIZEN_COOKIE), "Citizen")
    if citizen:
        return FileResponse(os.path.join(TEMPLATES_DIR, "file-complaint.html"))

    officer = _verify_session_token(request.cookies.get(OFFICER_COOKIE), "Officer")
    if officer:
        return RedirectResponse(url="/officer-dashboard", status_code=302)

    return RedirectResponse(url="/login", status_code=302)


@app.get("/file-complaint-step2")
@app.get("/file-complaint-step2.html")
def serve_file_complaint_step2(request: Request):
    """Protected Citizen complaint filing page (Step 2: Mandatory Photo Evidence)."""
    citizen = _verify_session_token(request.cookies.get(CITIZEN_COOKIE), "Citizen")
    if citizen:
        return FileResponse(os.path.join(TEMPLATES_DIR, "file-complaint-step2.html"))

    officer = _verify_session_token(request.cookies.get(OFFICER_COOKIE), "Officer")
    if officer:
        return RedirectResponse(url="/officer-dashboard", status_code=302)

    return RedirectResponse(url="/login", status_code=302)


@app.get("/file-complaint-step3")
@app.get("/file-complaint-step3.html")
def serve_file_complaint_step3(request: Request):
    """Protected Citizen Step 3 page; requires valid Citizen session AND uploaded Step 2 photo."""
    citizen = _verify_session_token(request.cookies.get(CITIZEN_COOKIE), "Citizen")
    if not citizen:
        officer = _verify_session_token(request.cookies.get(OFFICER_COOKIE), "Officer")
        if officer:
            return RedirectResponse(url="/officer-dashboard", status_code=302)
        return RedirectResponse(url="/login", status_code=302)

    photo_url = ACTIVE_PHOTO_DRAFTS.get(citizen["id"])
    if not is_valid_uploaded_photo_url(photo_url):
        return RedirectResponse(url="/file-complaint-step2.html", status_code=302)

    return FileResponse(os.path.join(TEMPLATES_DIR, "file-complaint-step3.html"))


@app.get("/file-complaint-step4")
@app.get("/file-complaint-step4.html")
def serve_file_complaint_step4(request: Request):
    """Protected Citizen Step 4 page; enforces Step 2 photo & Step 3 confirmed location."""
    citizen = _verify_session_token(request.cookies.get(CITIZEN_COOKIE), "Citizen")
    if not citizen:
        officer = _verify_session_token(request.cookies.get(OFFICER_COOKIE), "Officer")
        if officer:
            return RedirectResponse(url="/officer-dashboard", status_code=302)
        return RedirectResponse(url="/login", status_code=302)

    if not is_valid_uploaded_photo_url(ACTIVE_PHOTO_DRAFTS.get(citizen["id"])):
        return RedirectResponse(url="/file-complaint-step2.html", status_code=302)

    loc = ACTIVE_LOCATION_DRAFTS.get(citizen["id"])
    if not loc or not loc.get("confirmed"):
        return RedirectResponse(url="/file-complaint-step3.html", status_code=302)

    return FileResponse(os.path.join(TEMPLATES_DIR, "file-complaint-step4.html"))


@app.get("/officer")
@app.get("/officer.html")
@app.get("/officer-dashboard")
@app.get("/officer-dashboard.html")
def serve_officer_dashboard(request: Request):
    """Protected Ward Officer dashboard route strictly blocked from Citizens & guests."""
    officer = _verify_session_token(request.cookies.get(OFFICER_COOKIE), "Officer")
    if not officer:
        return FileResponse(os.path.join(STATIC_DIR, "access-denied.html"), status_code=403)
    return FileResponse(os.path.join(TEMPLATES_DIR, "officer-dashboard.html"))


@app.get("/track")
@app.get("/track.html")
@app.get("/track_progress")
@app.get("/track_progress.html")
def serve_citizen_track(request: Request):
    """Protected Citizen 9-stage Complaint Tracking page (track.html / track_progress.html)."""
    citizen = _verify_session_token(request.cookies.get(CITIZEN_COOKIE), "Citizen")
    if citizen:
        return FileResponse(os.path.join(TEMPLATES_DIR, "track.html"))

    officer = _verify_session_token(request.cookies.get(OFFICER_COOKIE), "Officer")
    if officer:
        return RedirectResponse(url="/officer-dashboard", status_code=302)

    return RedirectResponse(url="/login", status_code=302)


@app.get("/alerts")
@app.get("/alerts.html")
def serve_citizen_alerts(request: Request):
    """Protected Citizen Alerts & Notifications page strictly for authenticated Citizens."""
    citizen = _verify_session_token(request.cookies.get(CITIZEN_COOKIE), "Citizen")
    if citizen:
        return FileResponse(os.path.join(TEMPLATES_DIR, "alerts.html"))

    officer = _verify_session_token(request.cookies.get(OFFICER_COOKIE), "Officer")
    if officer:
        return RedirectResponse(url="/officer-dashboard", status_code=302)

    return RedirectResponse(url="/login", status_code=302)
