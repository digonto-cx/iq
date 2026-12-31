from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Request, Response, HTTPException, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from app.core.database import get_db
from app.core.security import (
    hash_password,
    verify_password,
    is_valid_gmail,
    generate_refer_code,
    create_access_token,
)
from app.core.device_guard import extract_real_device_info, is_same_device_for_refer
from app.core.config import settings

router = APIRouter()


class SignupRequest(BaseModel):
    full_name: str
    email: str
    password: str
    refer_code: str = ""
    device_model: str = ""
    device_fingerprint: str = ""
    screen_info: str = ""
    gpu_renderer: str = ""
    persistent_token: str = ""


class LoginRequest(BaseModel):
    email: str
    password: str
    device_model: str = ""
    device_fingerprint: str = ""
    screen_info: str = ""
    gpu_renderer: str = ""
    persistent_token: str = ""


def _enroll_free_mining(db, user_id: str):
    pkg_res = (
        db.table("mining_packages")
        .select("*")
        .eq("is_free", True)
        .eq("is_active", True)
        .limit(1)
        .execute()
    )
    if pkg_res.data:
        free_pkg = pkg_res.data[0]
        now = datetime.now(timezone.utc)
        db.table("user_mining_plans").insert({
            "user_id": user_id,
            "package_id": free_pkg["id"],
            "next_claim_at": now.isoformat(),  # জয়েন করার সাথে সাথেই প্রথম ক্লেইম করতে পারবে
            "expires_at": (now + timedelta(days=free_pkg["duration_days"])).isoformat(),
            "status": "active"
        }).execute()


@router.post("/signup")
async def signup(payload: SignupRequest, request: Request, response: Response):
    db = get_db()
    email = payload.email.strip().lower()
    full_name = payload.full_name.strip()
    refer_code_input = payload.refer_code.strip().upper()

    if len(full_name) < 2:
        raise HTTPException(status_code=400, detail="সঠিক নাম লিখুন।")

    if not is_valid_gmail(email):
        raise HTTPException(status_code=400, detail="শুধুমাত্র @gmail.com ইমেইল দিয়ে একাউন্ট খোলা যাবে।")

    if len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="পাসওয়ার্ড কমপক্ষে ৬ অক্ষরের হতে হবে।")

    existing = db.table("users").select("id").eq("email", email).limit(1).execute()
    if existing.data:
        raise HTTPException(status_code=400, detail="এই জিমেইল দিয়ে আগেই একাউন্ট খোলা হয়েছে।")

    # Extract Real Device Name + Signature
    device_info = extract_real_device_info(request, payload.model_dump())

    # Load Campaign & Refer Settings
    settings_res = db.table("app_settings").select("*").eq("id", 1).limit(1).execute()
    app_cfg = settings_res.data[0] if settings_res.data else {
        "normal_join_bonus": 10.0,
        "refer_join_bonus": 20.0,
        "referrer_bonus": 15.0,
    }

    # Generate unique refer code for new user
    new_refer_code = generate_refer_code()
    while db.table("users").select("id").eq("refer_code", new_refer_code).limit(1).execute().data:
        new_refer_code = generate_refer_code()

    referred_by_id = None
    refer_status = "none"
    join_bonus = float(app_cfg.get("normal_join_bonus", 10.0))
    referrer_row = None
    same_device = False
    rejection_reason = None

    # রেফার ফিল্ড খালি না থাকলে তবেই রেফার সিকিউরিটি চেক হবে
    if refer_code_input:
        ref_res = db.table("users").select("*").eq("refer_code", refer_code_input).limit(1).execute()
        if not ref_res.data:
            raise HTTPException(status_code=400, detail="প্রদত্ত রেফার কোডটি সঠিক নয়।")
        referrer_row = ref_res.data[0]

        same_device, rejection_reason = is_same_device_for_refer(referrer_row, device_info)
        if same_device:
            # একই ডিভাইস -> একাউন্ট তৈরি হবে, কিন্তু রেফার কাউন্ট বা বোনাস হবে না
            refer_status = "self_refer_blocked"
            join_bonus = 0.0
        else:
            refer_status = "valid"
            referred_by_id = referrer_row["id"]
            join_bonus = float(app_cfg.get("refer_join_bonus", 20.0))

    # Create User
    user_insert = {
        "full_name": full_name,
        "email": email,
        "password_hash": hash_password(payload.password),
        "balance": join_bonus,
        "total_earned": join_bonus,
        "refer_code": new_refer_code,
        "referred_by": referred_by_id,
        "refer_status": refer_status,
        "signup_device_id": device_info["device_id"],
        "signup_device_name": device_info["device_name"],
        "last_device_id": device_info["device_id"],
        "last_ip": device_info["ip"],
    }

    created = db.table("users").insert(user_insert).execute()
    if not created.data:
        raise HTTPException(status_code=500, detail="একাউন্ট তৈরি করতে সমস্যা হয়েছে।")
    new_user = created.data[0]

    # Join bonus transaction
    if join_bonus > 0:
        desc = "রেফার জয়েনিং বোনাস" if refer_status == "valid" else "ক্যাম্পেইন ওয়েলকাম বোনাস"
        db.table("transactions").insert({
            "user_id": new_user["id"],
            "tx_type": "join_bonus",
            "amount": join_bonus,
            "direction": "credit",
            "description": desc,
            "status": "completed"
        }).execute()

    # Referral logs & Referrer reward
    if referrer_row:
        ref_reward = float(app_cfg.get("referrer_bonus", 15.0)) if not same_device else 0.0

        db.table("referral_logs").insert({
            "referrer_id": referrer_row["id"],
            "referred_user_id": new_user["id"],
            "referrer_device_name": referrer_row.get("signup_device_name"),
            "referred_device_name": device_info["device_name"],
            "referrer_device_id": referrer_row.get("signup_device_id"),
            "referred_device_id": device_info["device_id"],
            "is_valid": not same_device,
            "rejection_reason": rejection_reason,
            "referrer_reward": ref_reward,
            "joiner_reward": join_bonus,
        }).execute()

        if not same_device:
            new_ref_balance = float(referrer_row["balance"]) + ref_reward
            new_ref_total = float(referrer_row["total_earned"]) + ref_reward
            new_ref_count = int(referrer_row["valid_refer_count"]) + 1

            db.table("users").update({
                "balance": new_ref_balance,
                "total_earned": new_ref_total,
                "valid_refer_count": new_ref_count
            }).eq("id", referrer_row["id"]).execute()

            db.table("transactions").insert({
                "user_id": referrer_row["id"],
                "tx_type": "refer_bonus",
                "amount": ref_reward,
                "direction": "credit",
                "description": f"{full_name} আপনার রেফারে জয়েন করেছেন",
                "status": "completed"
            }).execute()

    # Auto-activate Free Mining Package
    _enroll_free_mining(db, new_user["id"])

    # Set Auth Cookie
    token = create_access_token(new_user["id"], new_user.get("role", "user"))
    response.set_cookie(
        key="iq_auth",
        value=token,
        httponly=True,
        max_age=60 * 60 * 24 * settings.ACCESS_TOKEN_EXPIRE_DAYS,
        samesite="lax",
        secure=settings.ENVIRONMENT == "production",
    )

    msg = "একাউন্ট তৈরি হয়েছে!"
    if refer_status == "self_refer_blocked":
        msg = "একাউন্ট তৈরি হয়েছে (একই ডিভাইস হওয়ায় রেফার বোনাস যুক্ত হয়নি)।"
    elif join_bonus > 0:
        msg = f"স্বাগতম! আপনি {int(join_bonus)}৳ জয়েনিং বোনাস পেয়েছেন।"

    return {"ok": True, "message": msg}


@router.post("/login")
async def login(payload: LoginRequest, request: Request, response: Response):
    db = get_db()
    email = payload.email.strip().lower()

    res = db.table("users").select("*").eq("email", email).limit(1).execute()
    if not res.data:
        raise HTTPException(status_code=401, detail="ইমেইল বা পাসওয়ার্ড সঠিক নয়।")

    user = res.data[0]
    if not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="ইমেইল বা পাসওয়ার্ড সঠিক নয়।")

    if not user.get("is_active", True):
        raise HTTPException(status_code=403, detail="আপনার একাউন্টটি সাময়িকভাবে বন্ধ রয়েছে।")

    device_info = extract_real_device_info(request, payload.model_dump())
    db.table("users").update({
        "last_device_id": device_info["device_id"],
        "last_ip": device_info["ip"]
    }).eq("id", user["id"]).execute()

    token = create_access_token(user["id"], user.get("role", "user"))
    response.set_cookie(
        key="iq_auth",
        value=token,
        httponly=True,
        max_age=60 * 60 * 24 * settings.ACCESS_TOKEN_EXPIRE_DAYS,
        samesite="lax",
        secure=settings.ENVIRONMENT == "production",
    )

    return {"ok": True, "role": user.get("role", "user")}


@router.post("/logout")
async def logout():
    resp = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie("iq_auth")
    return resp
