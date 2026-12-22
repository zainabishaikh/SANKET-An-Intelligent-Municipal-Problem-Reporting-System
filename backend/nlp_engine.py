"""
Phase 8: Rule-Based Natural Language Processing (NLP) Engine for SANKET.

Deterministic civic text classifier, severity assessor, missing-parameter detector,
formal administrative petition generator, and ward-department routing engine.
"""

import math
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple


# Configurable geographical & similarity thresholds (no hardcoded distance checks)
CLUSTER_DISTANCE_THRESHOLD_KM: float = 1.5
SIMILARITY_SCORE_THRESHOLD: float = 0.48

STOPWORDS = {
    "the", "is", "are", "was", "were", "am", "be", "been", "being", "a", "an",
    "and", "or", "but", "if", "in", "on", "at", "to", "for", "of", "by", "with",
    "from", "near", "beside", "front", "behind", "this", "that", "these", "those",
    "there", "here", "my", "our", "your", "their", "his", "her", "it", "its",
    "very", "many", "much", "some", "lot", "big", "large", "small", "huge", "bad",
    "issue", "problem", "problems", "area", "place", "street", "city", "ward",
    "since", "days", "day", "weeks", "week", "hours", "hour", "today", "yesterday",
    "causing", "getting", "making", "please", "help", "fix", "repair", "people",
}


# Six municipal departments aligned with SANKET's SQLite3 officer queues
CATEGORY_RULES: Dict[str, Dict[str, Any]] = {
    "Roads and Infrastructure": {
        "department": "Roads and Infrastructure",
        "division": "Road Maintenance & Asphalt Infrastructure Division",
        "jurisdiction_code": "RMD-CIVIL",
        "keywords": [
            "pothole", "potholes", "road broken", "broken road", "bad road", "asphalt",
            "crater", "craters", "sinking road", "tar peeled", "road cave-in", "cave in",
            "sinkhole", "damaged road", "rough road", "speed breaker", "broken pavement",
            "bitumen", "gravel", "trench", "patchwork", "road hole", "bumpy", "footpath",
            "sidewalk", "divider", "traffic signal", "flyover", "bridge railing", "road"
        ],
    },
    "Water Supply": {
        "department": "Water Supply",
        "division": "Municipal Water Supply & Pipeline Maintenance Board",
        "jurisdiction_code": "WSB-HYDRO",
        "keywords": [
            "water leak", "water leakage", "leaking pipe", "pipeline burst", "pipe burst",
            "low water pressure", "no water", "drinking water", "dirty water",
            "contaminated water", "tap water", "water tanker", "pipe broken",
            "water supply stopped", "muddy water", "water line", "water pipe",
            "pipeline", "water shortage", "leaking tap", "water"
        ],
    },
    "Drainage and Sewerage": {
        "department": "Drainage and Sewerage",
        "division": "Storm Water Drainage & Urban Sewerage Directorate",
        "jurisdiction_code": "SWD-DRAIN",
        "keywords": [
            "drain", "drainage", "drainage overflow", "gutter", "overflowing drain",
            "sewage", "sewer", "manhole", "open manhole", "storm drain", "clogged drain",
            "waterlogging", "rainwater stagnant", "stagnant water", "gutter blocked",
            "sewage backflow", "septic", "nullah", "culvert", "blocked drain"
        ],
    },
    "Sanitation and Solid Waste Management": {
        "department": "Sanitation and Solid Waste Management",
        "division": "Sanitation & Solid Waste Management Department",
        "jurisdiction_code": "SWM-SANITATION",
        "keywords": [
            "garbage", "garbage accumulation", "trash", "waste", "dustbin", "dump yard",
            "litter", "plastic waste", "garbage heap", "waste not collected",
            "rotten garbage", "dead animal", "uncleaned", "sweeping", "debris",
            "rubbish", "dumping", "stench", "bin overflowing", "foul smell", "sanitation"
        ],
    },
    "Street Lighting and Electrical Maintenance": {
        "department": "Street Lighting and Electrical Maintenance",
        "division": "Municipal Street Lighting & Electrical Maintenance Division",
        "jurisdiction_code": "ELEC-ENERGY",
        "keywords": [
            "streetlight", "street light", "light not working", "dark street", "power cut",
            "transformer", "sparking", "hanging wire", "live wire", "electric pole",
            "short circuit", "voltage", "meter box", "wire fallen", "cable dangling",
            "electricity", "streetlamp", "blackout", "pole", "electrical"
        ],
    },
    "Other Municipal Services": {
        "department": "Other Municipal Services",
        "division": "General Municipal Services & Civic Amenities Division",
        "jurisdiction_code": "GEN-CIVIC",
        "keywords": [
            "park bench", "public toilet", "bus shelter", "bus stop", "sign board",
            "community hall", "playground", "cemetery", "stray dogs", "fallen tree",
            "tree branch", "mosquito", "fogging", "encroachment", "noise", "public amenity"
        ],
    },
}

CRITICAL_KEYWORDS = [
    "live wire", "sparking", "transformer blast", "fire", "explosion", "electrocution",
    "open manhole", "deep sinkhole", "burst pipeline flooding", "flooding inside home",
    "child fell", "fatal", "severe accident", "toxic", "poisonous", "collapse", "emergency"
]

HIGH_SEVERITY_KEYWORDS = [
    "accident", "accidents", "damaged vehicles", "bike slip", "hospital", "school",
    "overflowing sewage", "sewage overflowing", "overflowing drain", "drain overflowing",
    "blocked road", "no water for 3 days", "frequent falls",
    "danger", "dangerous", "urgent", "completely broken", "getting damaged",
    "contaminated", "unsafe", "burst", "major"
]

MEDIUM_SEVERITY_KEYWORDS = [
    "pothole", "potholes", "bad road", "garbage", "smell", "dark street", "leak",
    "leaking", "low pressure", "clogged", "uncleaned", "broken", "dirty", "overflow",
    "streetlight", "street light", "drain"
]

SLA_HOURS_BY_SEVERITY = {
    "Critical": 12,
    "High": 24,
    "Medium": 48,
    "Low": 72,
}

DURATION_PATTERN = re.compile(
    r"\b(since|for\s+\d+|yesterday|today|morning|evening|night|days?|weeks?|months?|hours?|hrs?|\d+\s*(d|day|days|wk|week|weeks|hr|hrs|hour|hours))\b",
    re.IGNORECASE,
)


def classify_complaint(text: str) -> Tuple[str, float, List[str], Dict[str, str], str]:
    """Score complaint text against the 6 municipal keyword taxonomies."""
    text_lower = text.lower()
    scores: Dict[str, float] = {}
    matched_map: Dict[str, List[str]] = {}

    for category, cfg in CATEGORY_RULES.items():
        score = 0.0
        matched: List[str] = []
        for kw in cfg["keywords"]:
            pattern = rf"\b{re.escape(kw)}\b"
            if re.search(pattern, text_lower):
                weight = 2.5 if " " in kw else 1.2
                # Slight boost for core multi-character non-generic words
                if kw in ("road", "water", "pole"):
                    weight = 0.8
                score += weight
                matched.append(kw)
        scores[category] = score
        matched_map[category] = matched

    best_category = max(scores, key=lambda k: scores[k])
    best_score = scores[best_category]

    if best_score <= 0:
        best_category = "Other Municipal Services"
        matched_kws: List[str] = []
        confidence = 65.0
        explanation = (
            "No specific specialized infrastructure keyword dominated; assigned to Other Municipal Services "
            "for general ward review."
        )
    else:
        matched_kws = matched_map[best_category][:6]
        confidence = round(min(98.0, 68.0 + (best_score * 6.5)), 1)
        kw_preview = ", ".join(f"'{k}'" for k in matched_kws[:4])
        explanation = (
            f"Matched domain terms ({kw_preview}) with a rule score of {best_score:.1f}, "
            f"routing to {CATEGORY_RULES[best_category]['department']}."
        )

    cfg = CATEGORY_RULES[best_category]
    return best_category, confidence, matched_kws, cfg, explanation


def assess_severity(text: str) -> Tuple[str, str]:
    """Determine severity level (Low, Medium, High, Critical) and human-readable reason."""
    text_lower = text.lower()

    crit_hits = [kw for kw in CRITICAL_KEYWORDS if re.search(rf"\b{re.escape(kw)}\b", text_lower)]
    if crit_hits:
        return (
            "Critical",
            f"Critical life/safety risk indicators detected ({', '.join(crit_hits[:3])}). Requires immediate dispatch.",
        )

    high_hits = [kw for kw in HIGH_SEVERITY_KEYWORDS if re.search(rf"\b{re.escape(kw)}\b", text_lower)]
    if high_hits:
        return (
            "High",
            f"High civic impact or hazard terms detected ({', '.join(high_hits[:3])}). Prioritized within 24 hours.",
        )

    med_hits = [kw for kw in MEDIUM_SEVERITY_KEYWORDS if re.search(rf"\b{re.escape(kw)}\b", text_lower)]
    if med_hits:
        return (
            "Medium",
            f"Standard civic service disruption indicators detected ({', '.join(med_hits[:3])}). Scheduled within 48 hours.",
        )

    return (
        "Low",
        "No immediate public safety hazard keywords detected; assigned standard municipal maintenance timeline (72 hours).",
    )


def detect_missing_info(
    combined_text: str,
    ward: str,
    landmark: str,
    additional_details: str = "",
) -> Dict[str, Any]:
    """Identify missing duration or operational detail needed before final dispatch."""
    missing_items: List[str] = []

    has_duration = bool(DURATION_PATTERN.search(combined_text))
    has_extra = len(additional_details.strip()) >= 8

    if len(landmark.strip()) < 3:
        missing_items.append("Clear street name or landmark")

    if not has_duration and not has_extra:
        missing_items.append("Approximate duration (e.g., since when the issue started) or impact details")

    if missing_items:
        return {
            "missing_info_required": True,
            "missing_items": missing_items,
            "missing_prompt": (
                "Please mention approximately how long this issue has existed (for example: 'for 4 days' or "
                "'since yesterday') or how many commuters/residents are affected so officials can prioritize accurately."
            ),
            "status_message": "Additional details needed before final submission.",
        }

    return {
        "missing_info_required": False,
        "missing_items": [],
        "missing_prompt": "",
        "status_message": "Your complaint contains the required information and is ready for review.",
    }


def generate_formal_petition(
    raw_text: str,
    additional_details: str,
    citizen_name: str,
    citizen_phone: str,
    category: str,
    department: str,
    division: str,
    severity: str,
    ward: str,
    landmark: str,
    gps_lat: Optional[float] = None,
    gps_lng: Optional[float] = None,
) -> Dict[str, str]:
    """Draft a structured administrative civic grievance petition."""
    today_str = datetime.now().strftime("%d %B %Y")
    subject = f"Formal Municipal Grievance Regarding {category} at {ward} ({severity} Priority)"

    coords_line = ""
    if gps_lat is not None and gps_lng is not None and (abs(gps_lat) > 0.0001 or abs(gps_lng) > 0.0001):
        coords_line = f"\nGPS Coordinates: {gps_lat:.6f}, {gps_lng:.6f}"

    clean_raw = raw_text.strip()
    clean_extra = additional_details.strip()
    extra_paragraph = (
        f"\nAdditional Field Context Provided by Citizen:\n{clean_extra}\n"
        if clean_extra
        else ""
    )

    body = (
        f"Date: {today_str}\n\n"
        f"To,\n"
        f"The Ward Officer / Competent Authority,\n"
        f"{department} ({division}),\n"
        f"Municipal Corporation.\n\n"
        f"Subject: {subject}\n\n"
        f"Respected Sir/Madam,\n\n"
        f"I would like to bring to your urgent notice a {severity.lower()}-severity civic issue "
        f"classified under '{category}' occurring in {ward}, located at or near: {landmark}.{coords_line}\n\n"
        f"Reported Problem Statement:\n"
        f"\"{clean_raw}\"\n"
        f"{extra_paragraph}\n"
        f"This condition is causing inconvenience and potential safety risks to local residents and commuters. "
        f"I kindly request the {department} inspection team to inspect the site at the earliest, assign maintenance personnel, "
        f"and resolve this matter at priority.\n\n"
        f"Thanking you,\n"
        f"{citizen_name}\n"
        f"Contact: {citizen_phone}"
    )

    return {
        "subject": subject,
        "draft": body,
    }


def analyze_complaint(
    raw_text: str,
    citizen_name: str = "Citizen",
    citizen_phone: str = "",
    ward: str = "",
    landmark: str = "",
    gps_lat: Optional[float] = None,
    gps_lng: Optional[float] = None,
    additional_details: str = "",
) -> Dict[str, Any]:
    """Run complete Step 4 NLP analysis, missing-info check, routing, and petition drafting."""
    combined_text = f"{raw_text.strip()} {additional_details.strip()}".strip()

    category, confidence, matched_keywords, cfg, classification_explanation = classify_complaint(combined_text)
    severity, severity_explanation = assess_severity(combined_text)
    missing_info = detect_missing_info(combined_text, ward, landmark, additional_details)

    petition = generate_formal_petition(
        raw_text=raw_text,
        additional_details=additional_details,
        citizen_name=citizen_name,
        citizen_phone=citizen_phone,
        category=category,
        department=cfg["department"],
        division=cfg["division"],
        severity=severity,
        ward=ward,
        landmark=landmark,
        gps_lat=gps_lat,
        gps_lng=gps_lng,
    )

    return {
        "status": "success",
        "category": category,
        "department": cfg["department"],
        "division": cfg["division"],
        "jurisdiction_code": cfg["jurisdiction_code"],
        "confidence": confidence,
        "matched_keywords": matched_keywords,
        "classification_explanation": classification_explanation,
        "severity": severity,
        "severity_explanation": severity_explanation,
        "sla_hours": SLA_HOURS_BY_SEVERITY.get(severity, 48),
        "ward": ward,
        "landmark": landmark,
        "missing_info_required": missing_info["missing_info_required"],
        "missing_items": missing_info["missing_items"],
        "missing_prompt": missing_info["missing_prompt"],
        "missing_status_message": missing_info["status_message"],
        "petition_subject": petition["subject"],
        "formal_draft": petition["draft"],
    }


def _normalize_ward(ward: str) -> str:
    return re.sub(r"\s+", " ", (ward or "").strip().lower())


def _meaningful_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z]{3,}", (text or "").lower())
    return {w for w in words if w not in STOPWORDS}


def haversine_km(
    lat1: Optional[float],
    lng1: Optional[float],
    lat2: Optional[float],
    lng2: Optional[float],
) -> Optional[float]:
    """Calculate distance in kilometers between two valid GPS points, or None if unavailable."""
    if lat1 is None or lng1 is None or lat2 is None or lng2 is None:
        return None
    if (abs(lat1) < 0.0001 and abs(lng1) < 0.0001) or (abs(lat2) < 0.0001 and abs(lng2) < 0.0001):
        return None

    r_earth = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * (math.sin(d_lambda / 2.0) ** 2)
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(r_earth * c, 3)


def _extract_domain_terms(text: str, category: str) -> set[str]:
    cfg = CATEGORY_RULES.get(category)
    if not cfg:
        return set()
    lower = (text or "").lower()
    return {kw for kw in cfg["keywords"] if re.search(rf"\b{re.escape(kw)}\b", lower)}


def detect_similar_complaints(
    target_complaint: Dict[str, Any],
    existing_complaints: List[Dict[str, Any]],
    distance_threshold_km: float = CLUSTER_DISTANCE_THRESHOLD_KM,
    score_threshold: float = SIMILARITY_SCORE_THRESHOLD,
) -> List[Dict[str, Any]]:
    """Find genuinely similar complaints matching category, location proximity, and domain terms."""
    target_id = target_complaint.get("id")
    target_cat = target_complaint.get("category", "")
    target_ward = _normalize_ward(target_complaint.get("ward", ""))
    target_text = target_complaint.get("raw_text", "")
    target_landmark = target_complaint.get("landmark", "")
    target_lat = target_complaint.get("gps_lat")
    target_lng = target_complaint.get("gps_lng")

    target_tokens = _meaningful_tokens(f"{target_text} {target_landmark}")
    target_domain = _extract_domain_terms(target_text, target_cat)

    matches: List[Dict[str, Any]] = []
    for item in existing_complaints:
        if target_id is not None and item.get("id") == target_id:
            continue

        item_cat = item.get("category", "")
        if item_cat != target_cat:
            continue

        item_ward = _normalize_ward(item.get("ward", ""))
        same_ward = bool(target_ward and item_ward and target_ward == item_ward)
        dist_km = haversine_km(target_lat, target_lng, item.get("gps_lat"), item.get("gps_lng"))
        nearby_gps = dist_km is not None and dist_km <= distance_threshold_km

        # Require geographical proximity via GPS or matching ward
        if dist_km is not None:
            if not nearby_gps and not same_ward:
                continue
        elif not same_ward:
            continue

        item_text = item.get("raw_text", "")
        item_landmark = item.get("landmark", "")
        item_tokens = _meaningful_tokens(f"{item_text} {item_landmark}")
        item_domain = _extract_domain_terms(item_text, item_cat)

        token_union = target_tokens | item_tokens
        token_jaccard = (len(target_tokens & item_tokens) / len(token_union)) if token_union else 0.0

        domain_union = target_domain | item_domain
        domain_overlap = (len(target_domain & item_domain) / len(domain_union)) if domain_union else 0.0

        geo_score = 0.0
        if nearby_gps:
            geo_score = 0.38 * max(0.25, 1.0 - (dist_km / max(distance_threshold_km, 0.1)))
        elif same_ward:
            geo_score = 0.28

        # Same category (0.35) + geo proximity (up to 0.38) + NLP/meaningful text overlap (up to 0.27)
        text_score = (0.17 * domain_overlap) + (0.10 * token_jaccard)
        total_score = round(0.35 + geo_score + text_score, 3)

        if total_score < score_threshold:
            continue

        reason_parts = [f"Same category ({target_cat})"]
        if dist_km is not None and nearby_gps:
            reason_parts.append(f"{dist_km:.2f} km apart")
        if same_ward:
            reason_parts.append(f"same {item.get('ward')}")
        shared_terms = sorted((target_domain & item_domain) | (target_tokens & item_tokens))
        if shared_terms:
            reason_parts.append(f"shared terms: {', '.join(shared_terms[:3])}")

        matches.append({
            "id": item.get("id"),
            "ticket_number": item.get("ticket_number"),
            "category": item_cat,
            "department": item.get("department"),
            "ward": item.get("ward"),
            "landmark": item.get("landmark"),
            "status": item.get("status"),
            "created_at": item.get("created_at"),
            "similarity_score": total_score,
            "distance_km": dist_km,
            "match_reason": "; ".join(reason_parts),
        })

    matches.sort(key=lambda m: (m["similarity_score"], -(m["distance_km"] or 999.0)), reverse=True)
    return matches


def build_nearby_clusters(
    complaints: List[Dict[str, Any]],
    distance_threshold_km: float = CLUSTER_DISTANCE_THRESHOLD_KM,
) -> List[Dict[str, Any]]:
    """Group complaints by category and geographical proximity into concentrated clusters."""
    clusters: List[Dict[str, Any]] = []
    assigned_ids: set[int] = set()

    for seed in complaints:
        seed_id = seed.get("id")
        if seed_id in assigned_ids:
            continue

        seed_cat = seed.get("category", "")
        seed_ward = _normalize_ward(seed.get("ward", ""))
        group = [seed]
        assigned_ids.add(seed_id)

        for candidate in complaints:
            cand_id = candidate.get("id")
            if cand_id in assigned_ids or candidate.get("category") != seed_cat:
                continue

            dist = haversine_km(
                seed.get("gps_lat"), seed.get("gps_lng"),
                candidate.get("gps_lat"), candidate.get("gps_lng"),
            )
            same_ward = seed_ward and _normalize_ward(candidate.get("ward", "")) == seed_ward
            if (dist is not None and dist <= distance_threshold_km) or (dist is None and same_ward):
                group.append(candidate)
                assigned_ids.add(cand_id)

        if len(group) < 2:
            continue

        ward_display = seed.get("ward", "Unknown Ward")
        landmark_short = (seed.get("landmark") or "").split(",")[0].strip()
        cluster_label = f"{landmark_short} \u2013 {ward_display}" if landmark_short else ward_display

        clusters.append({
            "cluster_label": cluster_label,
            "ward": ward_display,
            "category": seed_cat,
            "department": seed.get("department", seed_cat),
            "related_count": len(group),
            "status_summary": "Multiple complaints detected.",
            "distance_threshold_km": distance_threshold_km,
            "ticket_numbers": [c.get("ticket_number") for c in group],
            "complaints": [
                {
                    "id": c.get("id"),
                    "ticket_number": c.get("ticket_number"),
                    "category": c.get("category"),
                    "ward": c.get("ward"),
                    "landmark": c.get("landmark"),
                    "status": c.get("status"),
                    "severity": c.get("severity"),
                    "created_at": c.get("created_at"),
                }
                for c in group
            ],
        })

    clusters.sort(key=lambda cl: cl["related_count"], reverse=True)
    return clusters


# Extensible rule-based cross-department ProblemChain mapping
PROBLEMCHAIN_RULES: List[Dict[str, Any]] = [
    {
        "id": "water_leak_to_road_damage",
        "primary_category": "Water Supply",
        "primary_keywords": [
            "water leak", "water leakage", "leaking pipe", "pipe leak",
            "pipeline burst", "pipe burst", "pipe broken", "water pipe", "leaking"
        ],
        "secondary_category": "Roads and Infrastructure",
        "secondary_keywords": [
            "pothole", "potholes", "road damage", "damaged road", "broken road",
            "sinking road", "cave in", "road cave-in", "sinkhole", "asphalt", "crater"
        ],
        "root_cause_title": "Possible Underground Water Leakage Weakening Road Surface",
        "flow_chain": "Water Leakage \u2192 Soil Erosion / Road Weakening \u2192 Road Damage \u2192 Possible Infrastructure Risk",
        "explanation_template": (
            "Water supply leakage near {ward} ({proximity_note}) may seep into the road sub-base, "
            "softening the underlying soil and contributing to surface road damage or potholes."
        ),
        "recommended_action": (
            "Coordinate a joint inspection between Water Supply and Roads and Infrastructure teams "
            "to inspect underground pipes before resurfacing the road."
        ),
        "severity": "Critical",
    },
    {
        "id": "drainage_overflow_to_water_contamination",
        "primary_category": "Drainage and Sewerage",
        "primary_keywords": [
            "drain", "drainage", "drainage overflow", "overflowing drain",
            "sewage", "sewer", "sewage backflow", "overflowing"
        ],
        "secondary_category": "Water Supply",
        "secondary_keywords": [
            "dirty water", "contaminated water", "muddy water", "contamination",
            "foul smell", "drinking water", "tap water"
        ],
        "root_cause_title": "Possible Drainage Overflow Causing Water Contamination",
        "flow_chain": "Drainage Overflow \u2192 Subsurface Seepage \u2192 Water Contamination \u2192 Possible Public Health Risk",
        "explanation_template": (
            "Sewage or storm drain overflow reported in {ward} ({proximity_note}) may cross-contaminate "
            "nearby potable water pipelines or supply points."
        ),
        "recommended_action": (
            "Conduct immediate joint inspection by Drainage and Sewerage and Water Supply teams, "
            "clear the drain blockage, and test local drinking water quality."
        ),
        "severity": "Critical",
    },
    {
        "id": "garbage_to_drainage_blockage",
        "primary_category": "Sanitation and Solid Waste Management",
        "primary_keywords": [
            "garbage", "garbage accumulation", "garbage heap", "trash", "waste",
            "plastic waste", "debris", "litter", "uncleaned", "dumping"
        ],
        "secondary_category": "Drainage and Sewerage",
        "secondary_keywords": [
            "clogged", "clogged drain", "blocked drain", "drain", "drainage",
            "overflowing drain", "waterlogging", "stagnant water"
        ],
        "root_cause_title": "Possible Garbage Accumulation Blocking Storm Drainage",
        "flow_chain": "Garbage Accumulation \u2192 Storm Drain Clogging \u2192 Drainage Blockage \u2192 Possible Waterlogging Risk",
        "explanation_template": (
            "Uncollected solid waste and debris reported in {ward} ({proximity_note}) may enter nearby "
            "stormwater drains, obstructing flow and causing drainage overflow."
        ),
        "recommended_action": (
            "Dispatch Sanitation and Solid Waste Management crew to clear accumulated waste, "
            "followed by Drainage and Sewerage desilting."
        ),
        "severity": "High",
    },
    {
        "id": "broken_water_pipe_to_road_flooding",
        "primary_category": "Water Supply",
        "primary_keywords": [
            "pipeline burst", "pipe burst", "pipe broken", "broken water",
            "burst", "water line", "water pipe", "leaking pipe"
        ],
        "secondary_category": "Drainage and Sewerage",
        "secondary_keywords": [
            "waterlogging", "flooding", "stagnant water", "rainwater stagnant",
            "road flooding", "overflowing"
        ],
        "root_cause_title": "Possible Broken Water Pipeline Causing Local Flooding",
        "flow_chain": "Broken Water Pipeline \u2192 Pressurized Runoff \u2192 Road Flooding \u2192 Possible Commuter & Sub-Grade Risk",
        "explanation_template": (
            "A ruptured water supply pipeline reported in {ward} ({proximity_note}) may discharge continuous "
            "runoff exceeding roadside drainage capacity and causing local road flooding."
        ),
        "recommended_action": (
            "Water Supply engineering crew should isolate the ruptured line and coordinate with "
            "Drainage and Sewerage to clear accumulated surface water."
        ),
        "severity": "High",
    },
]


def _matches_any_keyword(text: str, keywords: List[str]) -> List[str]:
    lower = (text or "").lower()
    return [kw for kw in keywords if re.search(rf"\b{re.escape(kw)}\b", lower)]


def evaluate_problemchain_patterns(
    complaints: List[Dict[str, Any]],
    distance_threshold_km: float = CLUSTER_DISTANCE_THRESHOLD_KM,
) -> List[Dict[str, Any]]:
    """Detect possible cross-department cause-and-effect chains across nearby active complaints."""
    alerts: List[Dict[str, Any]] = []
    seen_alert_keys: set[Tuple[str, str]] = set()

    for rule in PROBLEMCHAIN_RULES:
        prim_candidates = []
        sec_candidates = []

        for c in complaints:
            if c.get("status") == "Closed":
                continue
            text_blob = f"{c.get('raw_text', '')} {c.get('formal_draft', '')}"
            if c.get("category") == rule["primary_category"]:
                hits = _matches_any_keyword(text_blob, rule["primary_keywords"])
                if hits:
                    prim_candidates.append((c, hits))
            elif c.get("category") == rule["secondary_category"]:
                hits = _matches_any_keyword(text_blob, rule["secondary_keywords"])
                if hits:
                    sec_candidates.append((c, hits))

        # Match spatially close primary & secondary issues within same ward or distance threshold
        ward_pairs: Dict[str, Dict[str, Any]] = {}
        for prim, p_hits in prim_candidates:
            p_ward = _normalize_ward(prim.get("ward", ""))
            for sec, s_hits in sec_candidates:
                if prim.get("id") == sec.get("id"):
                    continue
                s_ward = _normalize_ward(sec.get("ward", ""))
                dist = haversine_km(
                    prim.get("gps_lat"), prim.get("gps_lng"),
                    sec.get("gps_lat"), sec.get("gps_lng"),
                )
                same_ward = bool(p_ward and s_ward and p_ward == s_ward)
                within_gps = dist is not None and dist <= distance_threshold_km

                if dist is not None:
                    if not within_gps and not same_ward:
                        continue
                elif not same_ward:
                    continue

                ward_display = prim.get("ward") or sec.get("ward") or "Affected Ward"
                bucket = ward_pairs.setdefault(
                    p_ward or ward_display.lower(),
                    {
                        "ward": ward_display,
                        "tickets": [],
                        "distances": [],
                        "p_hits": set(),
                        "s_hits": set(),
                    },
                )
                for t in (prim.get("ticket_number"), sec.get("ticket_number")):
                    if t and t not in bucket["tickets"]:
                        bucket["tickets"].append(t)
                if dist is not None:
                    bucket["distances"].append(dist)
                bucket["p_hits"].update(p_hits[:3])
                bucket["s_hits"].update(s_hits[:3])

        for ward_key, info in ward_pairs.items():
            dedup_key = (ward_key, rule["root_cause_title"])
            if dedup_key in seen_alert_keys:
                continue
            seen_alert_keys.add(dedup_key)

            min_dist = min(info["distances"]) if info["distances"] else None
            if min_dist is not None and min_dist <= 0.5:
                confidence = "High Possible Match"
                prox_note = f"{min_dist:.2f} km apart"
            elif min_dist is not None:
                confidence = "Moderate Possible Match"
                prox_note = f"{min_dist:.2f} km apart"
            else:
                confidence = "Moderate Possible Match"
                prox_note = "same ward proximity"

            explanation = rule["explanation_template"].format(
                ward=info["ward"],
                proximity_note=prox_note,
            )
            evidence_terms = sorted(info["p_hits"])[:2] + sorted(info["s_hits"])[:2]
            if evidence_terms:
                explanation += f" Evidence keywords: {', '.join(evidence_terms)}."

            alerts.append({
                "ward": info["ward"],
                "primary_category": rule["primary_category"],
                "secondary_category": rule["secondary_category"],
                "root_cause_title": rule["root_cause_title"],
                "flow_chain": rule["flow_chain"],
                "explanation": explanation,
                "recommended_action": rule["recommended_action"],
                "related_tickets": ", ".join(sorted(info["tickets"])),
                "severity": rule["severity"],
                "confidence": confidence,
            })

    return alerts

