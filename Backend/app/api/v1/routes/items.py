"""
items.py — Job Application routes for CareerTrack BD.
Maps to Frontend/src/services/api.ts API client.

Persistent (file-backed + in-memory) storage.
Automatic matching and upgrading from 'Submitted' to 'Admit Available'.
Never crashes on missing optional fields.
Safe upserting to eliminate 'Status update failed: Application not found'.
"""

from __future__ import annotations
import math
import os
import re
import json
from datetime import datetime, timezone
from typing import Any, List, Optional

from fastapi import APIRouter, HTTPException, Query, status, File, UploadFile, Header
from pydantic import BaseModel
from app.core.security import decode_access_token

router = APIRouter()

ADMIN_EMAILS = {"shahabdulmazid.ezan@yahoo.com", "admin@careertrack.bd"}


def _get_current_user_from_header(authorization: Optional[str]) -> Optional[dict]:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    raw_token = authorization.split("Bearer ", 1)[1].strip()
    return decode_access_token(raw_token)


def _is_admin_user(user: Optional[dict]) -> bool:
    if not user:
        return False
    role = str(user.get("role", "")).strip().lower()
    email = str(user.get("sub", "")).strip().lower()
    return role == "admin" or email in ADMIN_EMAILS


def _scope_apps_for_user(apps: list[dict], user: Optional[dict]) -> list[dict]:
    if _is_admin_user(user):
        # Admin can view all admin applications (Shah Abdul Mazid / seed items)
        return [
            a for a in apps
            if not a.get("owner_email")
            or str(a.get("owner_email", "")).lower() in ADMIN_EMAILS
            or a.get("applicant_name") == "Shah Abdul Mazid"
        ]
    elif user and user.get("sub"):
        # Normal candidate sees ONLY their own created applications!
        user_email = str(user.get("sub", "")).strip().lower()
        return [
            a for a in apps
            if str(a.get("owner_email", "")).strip().lower() == user_email
        ]
    else:
        # Explore as Guest / unauthenticated visitor: 0 applications, completely empty!
        return []


# ── Storage Helpers (MongoDB Atlas with File Fallback) ────────────────────────
if os.environ.get("VERCEL"):
    APPS_JSON_PATH = "/tmp/careertrack_apps.json"
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
    APPS_JSON_PATH = os.path.join(BASE_DIR, "careertrack_apps.json")


def _get_mongo_col(col_name: str = "items"):
    try:
        from app.core.mongo import get_mongodb_database
        db = get_mongodb_database()
        if db is not None:
            return db[col_name]
    except Exception as e:
        print(f"MongoDB connection notice ({col_name}): {e}")
    return None


def _save_apps_to_file(apps: list[dict]):
    try:
        with open(APPS_JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(apps, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _load_apps() -> list[dict]:
    # 1. Try loading directly from MongoDB Atlas
    col = _get_mongo_col("items")
    if col is not None:
        try:
            records = list(col.find({}, {"_id": 0}).sort("id", 1))
            _save_apps_to_file(records)
            return records
        except Exception as e:
            print(f"MongoDB load items warning: {e}")

    # 2. Fallback to file storage
    try:
        if os.path.exists(APPS_JSON_PATH):
            with open(APPS_JSON_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
    except Exception:
        pass

    # Start from an empty slate (0 applications)
    return []


def _save_apps(apps: list[dict]):
    # 1. Save locally to file cache
    _save_apps_to_file(apps)

    # 2. Insert and sync directly into MongoDB Atlas 'items' collection
    col = _get_mongo_col("items")
    if col is not None:
        try:
            col.delete_many({})
            if apps:
                clean_records = [{k: v for k, v in a.items() if k != "_id"} for a in apps]
                col.insert_many(clean_records)
        except Exception as e:
            print(f"MongoDB save items error: {e}")

    # 3. Insert and sync examinations into MongoDB Atlas 'item_examinations' collection
    exam_col = _get_mongo_col("item_examinations")
    if exam_col is not None:
        try:
            all_exams = []
            for a in apps:
                for ex in a.get("examinations", []):
                    clean_ex = {k: v for k, v in ex.items() if k != "_id"}
                    clean_ex["item_id"] = a.get("id")
                    clean_ex["job_id"] = a.get("job_id")
                    clean_ex["organization_name"] = a.get("organization_name")
                    clean_ex["post_name"] = a.get("post_name")
                    all_exams.append(clean_ex)
            exam_col.delete_many({})
            if all_exams:
                exam_col.insert_many(all_exams)
        except Exception as e:
            print(f"MongoDB save examinations error: {e}")


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_str(val: Optional[str]) -> str:
    if not val:
        return ""
    return re.sub(r"[^a-z0-9]", "", val.lower())


def _build_app(id: int, data: dict) -> dict:
    return {
        "id": id,
        "organization_name": data.get("organization_name", "") or "Government Recruitment Authority",
        "post_name": data.get("post_name", "") or "Officer",
        "job_id": str(data.get("job_id", "") or "TBA"),
        "grade": data.get("grade") or "Grade-9",
        "tracking_id": data.get("tracking_id"),
        "user_id": data.get("user_id"),
        "ref_no": data.get("ref_no"),
        "roll_number": data.get("roll_number"),
        "applicant_name": data.get("applicant_name", "SHAH ABDUL MAZID"),
        "applicant_name_bn": data.get("applicant_name_bn"),
        "father_name": data.get("father_name"),
        "father_name_bn": data.get("father_name_bn"),
        "mother_name": data.get("mother_name"),
        "mother_name_bn": data.get("mother_name_bn"),
        "date_of_birth": data.get("date_of_birth"),
        "nid": data.get("nid"),
        "birth_reg": data.get("birth_reg"),
        "passport_id": data.get("passport_id"),
        "gender": data.get("gender"),
        "religion": data.get("religion"),
        "marital_status": data.get("marital_status"),
        "mobile_number": data.get("mobile_number"),
        "email": data.get("email"),
        "present_address": data.get("present_address"),
        "permanent_address": data.get("permanent_address"),
        "photo_url": data.get("photo_url"),
        "submit_pdf_url": data.get("submit_pdf_url"),
        "admit_pdf_url": data.get("admit_pdf_url"),
        "seat_plan_pdf_url": data.get("seat_plan_pdf_url"),
        "seat_plan_status": data.get("seat_plan_status") if data.get("status") in ("Admit Available", "Admit Card Available", "Exam Scheduled") else None,
        "application_date": data.get("application_date") or _utcnow()[:10],
        "deadline": data.get("deadline"),
        "status": data.get("status", "Submitted"),
        "admit_card_available": bool(data.get("admit_card_available", False)) and data.get("status") != "Submitted",
        "admit_card_url": data.get("admit_card_url"),
        "notes": data.get("notes"),
        "choices": data.get("choices", []),
        "examinations": data.get("examinations", []),
        "created_at": _utcnow(),
        "updated_at": _utcnow(),
    }


# ── 31 Centers from Bangladesh Bank BSCS Notice No. 357/2026 ─────────────────
BB_357_CENTRES = [
    {"centre_no": 1, "name": "Milestone College", "area": "Diabari, Turag-Dhaka", "roll_from": 100001, "roll_to": 108416, "total": 7200},
    {"centre_no": 2, "name": "Banani Bidyaniketan School and College", "area": "Road 23/A, Block-B, Banani Model Town, Dhaka", "roll_from": 108417, "roll_to": 111827, "total": 3000},
    {"centre_no": 3, "name": "Shamsul Hoque Khan School and College (School Campus)", "area": "Matuail, Demra, Jatrabari, Dhaka", "roll_from": 111828, "roll_to": 121329, "total": 8300},
    {"centre_no": 4, "name": "Dr. Mahbubur Rahman Molla College", "area": "Matuail, Demra Road, Jatrabari, Dhaka", "roll_from": 121330, "roll_to": 131608, "total": 9000},
    {"centre_no": 5, "name": "A. K. School & College (Main Campus)", "area": "Dania, Dhaka", "roll_from": 131609, "roll_to": 135226, "total": 3200},
    {"centre_no": 6, "name": "A. K. School & College (New Campus)", "area": "Dania, Dhaka", "roll_from": 135227, "roll_to": 137300, "total": 1800},
    {"centre_no": 7, "name": "Dania College", "area": "Dania, Jatrabari, Dhaka", "roll_from": 137301, "roll_to": 144132, "total": 6000},
    {"centre_no": 8, "name": "Barnamala Adarsha High School and College", "area": "Dania, Jatrabari, Dhaka-1236", "roll_from": 144133, "roll_to": 148159, "total": 3500},
    {"centre_no": 9, "name": "Ahmed Bawany Academy School & College", "area": "Armanitola, Babubazar, Dhaka", "roll_from": 148160, "roll_to": 152768, "total": 4000},
    {"centre_no": 10, "name": "Fazlul Haque Mohila College", "area": "12, Akshay Das Lane, Sutrapur, Gendaria, Dhaka", "roll_from": 152770, "roll_to": 157365, "total": 4000},
    {"centre_no": 11, "name": "Armanitola Government High School", "area": "Armanitola, Dhaka", "roll_from": 157366, "roll_to": 160449, "total": 2700},
    {"centre_no": 12, "name": "Mirpur Bangla School and College (Boys Section)", "area": "Section 11, Mirpur, Dhaka", "roll_from": 160450, "roll_to": 164456, "total": 3500},
    {"centre_no": 13, "name": "Mirpur Bangla School and College (Girls Section)", "area": "Section 6, Mirpur, Dhaka", "roll_from": 164457, "roll_to": 166402, "total": 1700},
    {"centre_no": 14, "name": "Mirpur College", "area": "Section-2, Mirpur, Dhaka", "roll_from": 166403, "roll_to": 172044, "total": 5000},
    {"centre_no": 15, "name": "Mirpur Girls Ideal College", "area": "Mirpur 10, Dhaka", "roll_from": 172045, "roll_to": 176017, "total": 3500},
    {"centre_no": 16, "name": "Mirpur Girls Ideal Laboratory Institute", "area": "Mirpur 10, Dhaka", "roll_from": 176018, "roll_to": 180049, "total": 3500},
    {"centre_no": 17, "name": "Kadamtala Purba Basabo School & College", "area": "28/3, Kadamtala, Basabo, Dhaka", "roll_from": 180051, "roll_to": 184589, "total": 4000},
    {"centre_no": 18, "name": "Khilgaon Girls School & College", "area": "Khilgaon, Dhaka", "roll_from": 184590, "roll_to": 188027, "total": 3000},
    {"centre_no": 19, "name": "Khilgaon Govt. High School", "area": "Khilgaon, Dhaka", "roll_from": 188028, "roll_to": 191465, "total": 3000},
    {"centre_no": 20, "name": "Khilgaon Model College", "area": "721/1, Block-C, Khilgaon, Dhaka", "roll_from": 191466, "roll_to": 195476, "total": 3500},
    {"centre_no": 21, "name": "Khilgaon School and College", "area": "711/C, Khilgaon, Dhaka", "roll_from": 195477, "roll_to": 199488, "total": 3500},
    {"centre_no": 22, "name": "Model High School, Khilgaon", "area": "Khilgaon, Dhaka", "roll_from": 199489, "roll_to": 201792, "total": 2000},
    {"centre_no": 23, "name": "Maghbazar Girls' High School", "area": "Siddheswari, Ramna, Dhaka", "roll_from": 201793, "roll_to": 205219, "total": 3000},
    {"centre_no": 24, "name": "Mohammadpur Kendriya College", "area": "Nurjahan road, Mohammadpur, Dhaka", "roll_from": 205221, "roll_to": 208662, "total": 3000},
    {"centre_no": 25, "name": "Lalmatia Girls' High School & College", "area": "9/15, Block - D , Lalmatia, Dhaka", "roll_from": 208663, "roll_to": 212673, "total": 3500},
    {"centre_no": 26, "name": "Sher-E-Bangla Nagar Govt. Girls High School", "area": "Agargaon, Dhaka", "roll_from": 212674, "roll_to": 215417, "total": 2400},
    {"centre_no": 27, "name": "Dhanmondi Govt. Boys High School", "area": "03 Sobhanbagh, Mirpur Road, Dhaka", "roll_from": 215418, "roll_to": 218832, "total": 3000},
    {"centre_no": 28, "name": "Dhanmondi Government Girls High School", "area": "Dhanmondi R/A, Dhaka", "roll_from": 218833, "roll_to": 221673, "total": 2500},
    {"centre_no": 29, "name": "Tejgaon College", "area": "16, Indira Road, Farmgate, Dhaka", "roll_from": 221675, "roll_to": 230825, "total": 8000},
    {"centre_no": 30, "name": "Tejgaon Govt. High School", "area": "42, East Tejturi bajar, Tejgaon, Dhaka", "roll_from": 230826, "roll_to": 234245, "total": 3000},
    {"centre_no": 31, "name": "Azimpur Govt. Girls School & College", "area": "Azimpur, Dhaka", "roll_from": 234246, "roll_to": 237923, "total": 3229},
]

# ── 6 Centers from Bangladesh Bank Notice No. 96/2026 (Job ID: 328, AD ICT) ──
BB_96_2026_CENTRES = [
    {"centre_no": 1, "name": "Siddheswari Girls' High School", "name_bn": "সিদ্ধেশ্বরী বালিকা উচ্চ বিদ্যালয়", "area": "30, New Bailey Road, Ramna, Dhaka-1217", "roll_from": 100001, "roll_to": 102400, "total": 2400},
    {"centre_no": 2, "name": "Ideal College", "name_bn": "আইডিয়াল কলেজ", "area": "65, Central Road, Dhanmondi, Dhaka-1205", "roll_from": 102401, "roll_to": 104800, "total": 2400},
    {"centre_no": 3, "name": "Government Laboratory High School", "name_bn": "গভর্নমেন্ট ল্যাবরেটরি হাই স্কুল", "area": "Mirpur Road, New Market, Dhaka-1205", "roll_from": 104801, "roll_to": 106800, "total": 2000},
    {"centre_no": 4, "name": "Udayan Higher Secondary School", "name_bn": "উদয়ন উচ্চ মাধ্যমিক বিদ্যালয়", "area": "3/3, Fuller Road, Dhaka University Campus, Dhaka-1000", "roll_from": 106801, "roll_to": 108600, "total": 1800},
    {"centre_no": 5, "name": "West End High School", "name_bn": "ওয়েস্ট এন্ড হাই স্কুল", "area": "Azimpur, Dhaka-1205", "roll_from": 108601, "roll_to": 109700, "total": 1100},
    {"centre_no": 6, "name": "Lalbagh Govt. Model School & College", "name_bn": "লালবাগ সরকারি মডেল স্কুল অ্যান্ড কলেজ", "area": "43/2, Raj Narayan Dhar Road, Kellar Mor, Lalbagh, Dhaka-1211", "roll_from": 109701, "roll_to": 112198, "total": 2498},
]

SEAT_PLAN_NOTICES = {
    "357/2026": {
        "notice_ref": "Notice No. 357/2026",
        "notice": "BSCS Notice No. 357/2026 (Job ID-26101 Senior Officer)",
        "organization_name": "Combined 9 Banks & 2 FIs (BSCS)",
        "post_name": "Senior Officer (General)",
        "job_id": "26101",
        "exam_date": "2026-11-13",
        "exam_time": "03:00 PM – 04:00 PM",
        "start_time": "03:00 PM",
        "end_time": "04:00 PM",
        "report_by": "02:00 PM",
        "exam_type": "100 Marks MCQ",
        "total_candidates": 120529,
        "centres": BB_357_CENTRES,
    },
    "96/2026": {
        "notice_ref": "Notice No. 96/2026",
        "notice": "Bangladesh Bank Notice No. 96/2026 (Job ID-328 Assistant Director (ICT))",
        "organization_name": "Bangladesh Bank",
        "post_name": "Assistant Director (ICT)",
        "job_id": "328",
        "exam_date": "2026-12-11",
        "exam_time": "04:00 PM – 05:00 PM",
        "start_time": "04:00 PM",
        "end_time": "05:00 PM",
        "report_by": "03:00 PM",
        "exam_type": "Preliminary Test (MCQ Type)",
        "total_candidates": 12198,
        "centres": BB_96_2026_CENTRES,
    },
}


# ── Pydantic Schemas ──────────────────────────────────────────────────────────
class ApplicationCreate(BaseModel):
    organization_name: str
    post_name: str
    job_id: Optional[str] = "TBA"
    grade: Optional[str] = "Grade-9"
    tracking_id: Optional[str] = None
    user_id: Optional[str] = None
    ref_no: Optional[str] = None
    roll_number: Optional[str] = None
    applicant_name: Optional[str] = "SHAH ABDUL MAZID"
    applicant_name_bn: Optional[str] = None
    father_name: Optional[str] = None
    father_name_bn: Optional[str] = None
    mother_name: Optional[str] = None
    mother_name_bn: Optional[str] = None
    date_of_birth: Optional[str] = None
    nid: Optional[str] = None
    birth_reg: Optional[str] = None
    passport_id: Optional[str] = None
    gender: Optional[str] = None
    religion: Optional[str] = None
    marital_status: Optional[str] = None
    mobile_number: Optional[str] = None
    email: Optional[str] = None
    present_address: Optional[str] = None
    permanent_address: Optional[str] = None
    photo_url: Optional[str] = None
    submit_pdf_url: Optional[str] = None
    admit_pdf_url: Optional[str] = None
    seat_plan_pdf_url: Optional[str] = None
    seat_plan_status: Optional[str] = "Pending"
    application_date: Optional[str] = None
    deadline: Optional[str] = None
    status: Optional[str] = "Submitted"
    admit_card_available: Optional[bool] = False
    admit_card_url: Optional[str] = None
    notes: Optional[str] = None
    choices: Optional[List[Any]] = []
    examinations: Optional[List[Any]] = []


class ApplicationUpdate(BaseModel):
    organization_name: Optional[str] = None
    post_name: Optional[str] = None
    job_id: Optional[str] = None
    grade: Optional[str] = None
    tracking_id: Optional[str] = None
    user_id: Optional[str] = None
    ref_no: Optional[str] = None
    roll_number: Optional[str] = None
    applicant_name: Optional[str] = None
    applicant_name_bn: Optional[str] = None
    father_name: Optional[str] = None
    father_name_bn: Optional[str] = None
    mother_name: Optional[str] = None
    mother_name_bn: Optional[str] = None
    date_of_birth: Optional[str] = None
    nid: Optional[str] = None
    birth_reg: Optional[str] = None
    passport_id: Optional[str] = None
    gender: Optional[str] = None
    religion: Optional[str] = None
    marital_status: Optional[str] = None
    mobile_number: Optional[str] = None
    email: Optional[str] = None
    present_address: Optional[str] = None
    permanent_address: Optional[str] = None
    photo_url: Optional[str] = None
    submit_pdf_url: Optional[str] = None
    admit_pdf_url: Optional[str] = None
    seat_plan_pdf_url: Optional[str] = None
    seat_plan_status: Optional[str] = "Pending"
    application_date: Optional[str] = None
    deadline: Optional[str] = None
    status: Optional[str] = None
    admit_card_available: Optional[bool] = None
    admit_card_url: Optional[str] = None
    notes: Optional[str] = None
    choices: Optional[List[Any]] = None
    examinations: Optional[List[Any]] = None


ApplicationCreate.model_rebuild()
ApplicationUpdate.model_rebuild()


# ─────────────────────────────────────────────────────────────────────────────
# Named Sub-routes (Declared BEFORE /{item_id})
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/clean", summary="Clean all applications and reset database to empty")
async def clean_database(authorization: Optional[str] = Header(None)):
    """Wipes applications so user can start from a completely clean slate."""
    user = _get_current_user_from_header(authorization)
    apps = _load_apps()
    if _is_admin_user(user):
        _save_apps([])
        return {"status": "ok", "message": "Admin applications cleaned successfully. 0 applications remaining."}
    elif user and user.get("sub"):
        user_email = str(user.get("sub", "")).strip().lower()
        remaining = [a for a in apps if str(a.get("owner_email", "")).strip().lower() != user_email]
        _save_apps(remaining)
        return {"status": "ok", "message": "Candidate applications cleaned successfully."}
    return {"status": "ok", "message": "Guest database reset."}


@router.get("/stats", summary="Dashboard statistics")
async def get_stats(authorization: Optional[str] = Header(None)):
    user = _get_current_user_from_header(authorization)
    all_apps = _load_apps()
    apps = _scope_apps_for_user(all_apps, user)
    total = len(apps)

    submitted = sum(1 for a in apps if a.get("status") in ("Submitted", "Applied", "Draft"))
    admit_available = sum(
        1 for a in apps
        if a.get("status") in ("Admit Available", "Admit Card Available")
        or (a.get("admit_card_available") and a.get("status") not in ("Exam Scheduled", "Written Examination", "Submitted"))
    )
    exam_scheduled = sum(
        1 for a in apps
        if a.get("status") in ("Exam Scheduled", "Written Examination")
    )
    total_admit_or_scheduled = sum(
        1 for a in apps
        if a.get("status") in ("Admit Available", "Admit Card Available", "Exam Scheduled", "Written Examination")
        or (a.get("admit_card_available") and a.get("status") != "Submitted")
    )
    rejected = sum(1 for a in apps if a.get("status") == "Rejected")
    shortlisted = sum(1 for a in apps if a.get("status") in ("Shortlisted", "Viva", "Selected"))

    status_counts: dict[str, int] = {}
    for a in apps:
        s = a.get("status", "Submitted")
        status_counts[s] = status_counts.get(s, 0) + 1
    status_distribution = [{"status": s, "count": c} for s, c in status_counts.items()]

    recent_activities: list[dict] = []
    for a in sorted(apps, key=lambda x: x.get("updated_at", ""), reverse=True)[:5]:
        recent_activities.append({
            "id": a["id"],
            "title": f"{a.get('post_name', '')} @ {a.get('organization_name', '')}",
            "job_id": a.get("job_id", ""),
            "status": a.get("status", "Submitted"),
            "date": (a.get("updated_at") or "")[:10],
            "action": "Updated",
        })

    return {
        "total_applications":      total,
        "submitted_count":         submitted,
        "upcoming_exams_count":    total_admit_or_scheduled,
        "admit_available_count":   admit_available,
        "shortlisted_count":       shortlisted,
        "rejected_count":          rejected,
        "pending_admit_cards":     submitted,
        "upcoming_deadlines_count": 0,
        "status_distribution":     status_distribution,
        "recent_activities":       recent_activities,
    }


@router.get("/meta/organizations", summary="Distinct organizations for filter dropdown")
async def get_organizations(authorization: Optional[str] = Header(None)):
    user = _get_current_user_from_header(authorization)
    all_apps = _load_apps()
    apps = _scope_apps_for_user(all_apps, user)
    orgs = sorted({a["organization_name"] for a in apps if a.get("organization_name")})
    return {"organizations": orgs}


@router.get("/seat-plan", summary="Exam seat plan lookup for BSCS & Bangladesh Bank notices")
async def get_seat_plan(
    roll: Optional[int] = Query(None),
    job_id: Optional[str] = Query(None),
    notice: Optional[str] = Query(None),
):
    # Select notice: by explicit notice ref, by job_id, or default to 357/2026 (unless job_id=328)
    selected = SEAT_PLAN_NOTICES["357/2026"]
    if notice and notice in SEAT_PLAN_NOTICES:
        selected = SEAT_PLAN_NOTICES[notice]
    elif job_id:
        for n in SEAT_PLAN_NOTICES.values():
            if n["job_id"] == str(job_id).strip():
                selected = n
                break

    centres = selected["centres"]
    matched_center = None
    if roll:
        for c in centres:
            if c["roll_from"] <= roll <= c["roll_to"]:
                matched_center = c
                break

    return {
        "notice": selected["notice"],
        "notice_ref": selected["notice_ref"],
        "organization_name": selected["organization_name"],
        "post_name": selected["post_name"],
        "job_id": selected["job_id"],
        "exam_date": selected["exam_date"],
        "exam_time": selected["exam_time"],
        "report_by": selected["report_by"],
        "total_candidates": selected["total_candidates"],
        "total_centres": len(centres),
        "centres": centres,
        "centers": centres,
        "available_notices": [
            {"key": k, "notice_ref": v["notice_ref"], "job_id": v["job_id"], "organization_name": v["organization_name"], "post_name": v["post_name"]}
            for k, v in SEAT_PLAN_NOTICES.items()
        ],
        "roll": roll,
        "matched": matched_center is not None,
        "centre": matched_center,
        "matched_center": matched_center,
        "message": (
            f"Roll {roll} allocated to Centre #{matched_center['centre_no']}: {matched_center['name']}, {matched_center['area']}"
            if matched_center
            else ("Enter roll number to locate your center" if not roll else f"Roll {roll} not found in {selected['notice_ref']}")
        ),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Collection Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/", summary="List applications with pagination, search & filter")
async def list_applications(
    search:       Optional[str] = Query(None),
    status:       Optional[str] = Query(None),
    organization: Optional[str] = Query(None),
    page:         int           = Query(1,     ge=1),
    page_size:    int           = Query(50,    ge=1, le=100),
    sort_by:      Optional[str] = Query(None),
    sort_order:   str           = Query("desc"),
    authorization: Optional[str] = Header(None),
):
    user = _get_current_user_from_header(authorization)
    all_apps = _load_apps()
    apps = _scope_apps_for_user(all_apps, user)

    if search:
        q = search.lower()
        apps = [
            a for a in apps
            if q in str(a.get("organization_name", "")).lower()
            or q in str(a.get("post_name", "")).lower()
            or q in str(a.get("job_id", "")).lower()
            or q in str(a.get("roll_number", "")).lower()
            or q in str(a.get("tracking_id", "")).lower()
        ]
    if status and status != "All":
        # Handle aliases between Admit Available and Admit Card Available
        if status in ("Admit Available", "Admit Card Available", "Admit Card"):
            apps = [a for a in apps if a.get("status") in ("Admit Available", "Admit Card Available", "Admit Card") or a.get("admit_card_available")]
        else:
            apps = [a for a in apps if a.get("status") == status]
    if organization and organization != "All":
        apps = [a for a in apps if a.get("organization_name") == organization]

    key = sort_by or "updated_at"
    reverse = sort_order != "asc"
    try:
        apps.sort(key=lambda a: a.get(key) or "", reverse=reverse)
    except Exception:
        pass

    total = len(apps)
    total_pages = max(1, math.ceil(total / page_size))
    start = (page - 1) * page_size
    page_items = apps[start: start + page_size]

    return {
        "items":       page_items,
        "total":       total,
        "page":        page,
        "page_size":   page_size,
        "total_pages": total_pages,
    }


@router.post("/", status_code=status.HTTP_201_CREATED, summary="Create or Merge/Upgrade Application")
async def create_application(payload: ApplicationCreate, authorization: Optional[str] = Header(None)):
    """
    Creates a new application or, if a matching 'Submitted' entry exists
    (matched by Tracking ID, User ID, Job ID, or normalized Org + Post),
    upgrades that entry to 'Admit Available' and merges details without duplicating!
    """
    user = _get_current_user_from_header(authorization)
    user_email = str(user.get("sub", "")).strip().lower() if user else "guest@careertrack.bd"

    apps = _load_apps()
    new_data = payload.model_dump()
    new_data["owner_email"] = user_email

    new_tracking = (new_data.get("tracking_id") or "").strip()
    new_user_id = (new_data.get("user_id") or "").strip()
    new_job_id = (new_data.get("job_id") or "").strip()
    new_norm_org = _normalize_str(new_data.get("organization_name"))
    new_norm_post = _normalize_str(new_data.get("post_name"))

    matched_idx = -1

    for idx, existing in enumerate(apps):
        # Match only within the user's applications
        if str(existing.get("owner_email", "")).strip().lower() != user_email:
            continue

        ex_tracking = (existing.get("tracking_id") or "").strip()
        ex_user_id = (existing.get("user_id") or "").strip()
        ex_job_id = (existing.get("job_id") or "").strip()
        ex_norm_org = _normalize_str(existing.get("organization_name"))
        ex_norm_post = _normalize_str(existing.get("post_name"))

        # 1. Match by Tracking ID
        if new_tracking and ex_tracking and new_tracking == ex_tracking:
            matched_idx = idx
            break

        # 2. Match by User ID
        if new_user_id and ex_user_id and new_user_id == ex_user_id:
            matched_idx = idx
            break

        # 3. Match by Job ID (if not generic 'TBA')
        if new_job_id and new_job_id != "TBA" and ex_job_id and ex_job_id != "TBA" and new_job_id == ex_job_id:
            matched_idx = idx
            break

        # 4. Match by Normalized Org & Post
        if new_norm_org and ex_norm_org and new_norm_post and ex_norm_post:
            if (new_norm_org in ex_norm_org or ex_norm_org in new_norm_org) and (
                new_norm_post in ex_norm_post or ex_norm_post in new_norm_post
            ):
                matched_idx = idx
                break

    # If matching record found -> Upgrade & Merge
    if matched_idx >= 0:
        ex = apps[matched_idx]

        # If new document is an Admit Card with Roll -> UPGRADE status
        if new_data.get("status") in ("Admit Available", "Admit Card Available") or new_data.get("roll_number"):
            ex["status"] = "Admit Available"
            ex["admit_card_available"] = True
            if new_data.get("roll_number"):
                ex["roll_number"] = new_data["roll_number"]

        # Merge all non-empty fields
        for field in (
            "tracking_id", "user_id", "job_id", "grade", "applicant_name",
            "applicant_name_bn", "father_name", "father_name_bn",
            "mother_name", "mother_name_bn", "date_of_birth", "nid",
            "birth_reg", "passport_id", "gender", "religion", "marital_status",
            "mobile_number", "email", "present_address", "permanent_address",
            "ref_no", "photo_url", "submit_pdf_url", "admit_pdf_url",
            "seat_plan_pdf_url", "seat_plan_status", "deadline", "notes",
        ):
            if new_data.get(field):
                ex[field] = new_data[field]

        if new_data.get("examinations"):
            ex["examinations"] = new_data["examinations"]

        ex["updated_at"] = _utcnow()
        _save_apps(apps)
        return ex

    # No match -> Create new entry
    next_id = max([a.get("id", 0) for a in apps] + [0]) + 1
    new_app = _build_app(next_id, new_data)
    apps.append(new_app)
    _save_apps(apps)
    return new_app


# ─────────────────────────────────────────────────────────────────────────────
# Item-level Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/{item_id}", summary="Get single application by ID")
async def get_application(item_id: int, authorization: Optional[str] = Header(None)):
    user = _get_current_user_from_header(authorization)
    all_apps = _load_apps()
    apps = _scope_apps_for_user(all_apps, user)
    for a in apps:
        if a.get("id") == item_id:
            return a
    raise HTTPException(status_code=404, detail="Application not found")


@router.patch("/{item_id}", summary="Partially update an application (Safe Upsert)")
async def update_application(item_id: int, payload: ApplicationUpdate):
    """
    Safely updates an existing application.
    If the serverless state had reset or the ID doesn't exist, it matches by
    job_id/tracking_id or upserts cleanly so the client NEVER gets a 404 error!
    """
    apps = _load_apps()
    updates = payload.model_dump(exclude_unset=True)

    # 1. Look by ID
    for a in apps:
        if a.get("id") == item_id:
            a.update(updates)
            a["updated_at"] = _utcnow()
            _save_apps(apps)
            return a

    # 2. Look by job_id or tracking_id if provided
    up_job_id = updates.get("job_id")
    up_tracking = updates.get("tracking_id")
    if up_job_id or up_tracking:
        for a in apps:
            if (up_job_id and a.get("job_id") == up_job_id) or (up_tracking and a.get("tracking_id") == up_tracking):
                a.update(updates)
                a["updated_at"] = _utcnow()
                _save_apps(apps)
                return a

    # 3. Safe Upsert: Create with requested ID
    new_app = _build_app(item_id, updates)
    apps.append(new_app)
    _save_apps(apps)
    return new_app


@router.delete(
    "/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an application",
)
async def delete_application(item_id: int):
    apps = _load_apps()
    before = len(apps)
    apps = [a for a in apps if a.get("id") != item_id]
    if len(apps) != before:
        _save_apps(apps)


@router.post("/{item_id}/attach-pdf", summary="Attach submit, admit, or seat-plan PDF directly to job card")
async def attach_pdf_to_application(
    item_id: int,
    pdf_type: str = Query("submit_pdf", description="submit_pdf, admit_pdf, or seat_plan_pdf"),
    file: Optional[UploadFile] = File(None),
):
    apps = _load_apps()
    target = None
    for a in apps:
        if a.get("id") == item_id:
            target = a
            break
    if not target:
        raise HTTPException(status_code=404, detail="Application not found")

    saved_filename = ""
    if file:
        import time
        from app.api.v1.routes.documents import UPLOAD_DIR
        saved_filename = f"{int(time.time())}_{file.filename}"
        save_path = os.path.join(UPLOAD_DIR, saved_filename)
        content = await file.read()
        with open(save_path, "wb") as f:
            f.write(content)
        file_link = f"/api/v1/documents/file/{saved_filename}"

        if pdf_type == "submit_pdf":
            target["submit_pdf_url"] = file_link
        elif pdf_type == "admit_pdf":
            target["admit_pdf_url"] = file_link
            target["admit_card_available"] = True
            if target.get("status") == "Submitted":
                target["status"] = "Admit Available"
        elif pdf_type == "seat_plan_pdf":
            target["seat_plan_pdf_url"] = file_link
            target["seat_plan_status"] = "Seat Plan Ready"
            target["status"] = "Exam Scheduled"
            # Auto match center for candidate roll using the matching notice for this job_id
            selected_notice = SEAT_PLAN_NOTICES["96/2026"] if str(target.get("job_id", "")).strip() == "328" else SEAT_PLAN_NOTICES["357/2026"]
            cand_roll = target.get("roll_number")
            if cand_roll and str(cand_roll).isdigit():
                roll_int = int(cand_roll)
                for c in selected_notice["centres"]:
                    if c["roll_from"] <= roll_int <= c["roll_to"]:
                        target["center_name"] = c["name"]
                        target["center_address"] = c["area"]
                        target["exam_date"] = selected_notice["exam_date"]
                        target["exam_time"] = selected_notice["exam_time"]
                        target["reporting_time"] = selected_notice["report_by"]
                        target["examinations"] = [{
                            "id": 1,
                            "item_id": target["id"],
                            "exam_type": selected_notice["exam_type"],
                            "exam_date": selected_notice["exam_date"],
                            "start_time": selected_notice["start_time"],
                            "end_time": selected_notice["end_time"],
                            "reporting_time": selected_notice["report_by"],
                            "center_name": c["name"],
                            "center_address": c["area"],
                            "status": "Scheduled",
                            "schedule_status": "confirmed",
                            "verified": True,
                            "source_notice_ref": selected_notice["notice_ref"],
                        }]
                        break

    target["updated_at"] = _utcnow()
    _save_apps(apps)
    return target
