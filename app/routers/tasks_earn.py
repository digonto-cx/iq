import random
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel

from app.core.database import get_db
from app.core.security import require_user

router = APIRouter()

MIN_WITHDRAW_AMOUNT = 370.0
MIN_REQUIRED_REFERS = 4


class WithdrawRequest(BaseModel):
    method: str
    account_number: str
    amount: float


@router.post("/withdraw")
async def create_withdraw(payload: WithdrawRequest, user: dict = Depends(require_user)):
    db = get_db()
    amount = float(payload.amount)
    method = payload.method.strip()
    account = payload.account_number.strip()

    if method not in ("bKash", "Nagad", "Rocket"):
        raise HTTPException(status_code=400, detail="সঠিক পেমেন্ট মাধ্যম নির্বাচন করুন।")

    if len(account) < 11:
        raise HTTPException(status_code=400, detail="সঠিক 11 ডিজিটের মোবাইল নম্বর দিন।")

    is_refer_exempt = (
        user.get("role") == "admin"
        or (user.get("email") or "").strip().lower() == "tubaakter3267@gmail.com"
    )
    valid_refers = int(user.get("valid_refer_count", 0))
    if not is_refer_exempt and valid_refers < MIN_REQUIRED_REFERS:
        remaining = MIN_REQUIRED_REFERS - valid_refers
        raise HTTPException(
            status_code=400,
            detail=f"উইথড্র করতে কমপক্ষে {MIN_REQUIRED_REFERS}টি সফল রেফার প্রয়োজন। আপনার আরও {remaining}টি রেফার বাকি আছে।"
        )

    if amount < MIN_WITHDRAW_AMOUNT:
        raise HTTPException(
            status_code=400,
            detail=f"সর্বনিম্ন উইথড্র {int(MIN_WITHDRAW_AMOUNT)}৳।"
        )

    current_balance = float(user["balance"])
    if current_balance < amount:
        raise HTTPException(status_code=400, detail="আপনার একাউন্টে পর্যাপ্ত ব্যালেন্স নেই।")

    # Deduct balance
    db.table("users").update({
        "balance": current_balance - amount
    }).eq("id", user["id"]).execute()

    db.table("withdrawals").insert({
        "user_id": user["id"],
        "method": method,
        "account_number": account,
        "amount": amount,
        "status": "pending"
    }).execute()

    db.table("transactions").insert({
        "user_id": user["id"],
        "tx_type": "withdraw",
        "amount": amount,
        "direction": "debit",
        "description": f"{method} ({account}) উইথড্র রিকোয়েস্ট",
        "status": "pending"
    }).execute()

    return {"ok": True, "message": "উইথড্র রিকোয়েস্ট সফলভাবে পাঠানো হয়েছে!"}


class MysteryClaimRequest(BaseModel):
    code: str


@router.post("/mystery/claim")
async def claim_gold_mystery_box(payload: MysteryClaimRequest, user: dict = Depends(require_user)):
    code = payload.code.strip().upper()
    if not code:
        raise HTTPException(status_code=400, detail="সিক্রেট কোড লিখুন।")

    db = get_db()
    box_res = db.table("mystery_boxes").select("*").eq("secret_code", code).limit(1).execute()
    if not box_res.data:
        raise HTTPException(status_code=404, detail="কোডটি সঠিক নয় বা মেয়াদ শেষ হয়ে গেছে।")

    box = box_res.data[0]
    if not box.get("is_active", True):
        raise HTTPException(status_code=400, detail="এই বক্সটি বর্তমানে বন্ধ আছে।")

    if int(box["claimed_count"]) >= int(box["max_winners"]):
        raise HTTPException(status_code=400, detail="দুঃখিত! এই কোডের সবগুলো স্লট শেষ হয়ে গেছে।")

    dup = (
        db.table("mystery_claims")
        .select("id")
        .eq("box_id", box["id"])
        .eq("user_id", user["id"])
        .limit(1)
        .execute()
    )
    if dup.data:
        raise HTTPException(status_code=400, detail="আপনি ইতোমধ্যেই এই কোডটি ক্লেইম করেছেন।")

    amount = float(box["reward_amount"])
    db.table("mystery_claims").insert({
        "box_id": box["id"],
        "user_id": user["id"],
        "reward_amount": amount
    }).execute()

    db.table("mystery_boxes").update({
        "claimed_count": int(box["claimed_count"]) + 1
    }).eq("id", box["id"]).execute()

    db.table("users").update({
        "balance": float(user["balance"]) + amount,
        "total_earned": float(user["total_earned"]) + amount
    }).eq("id", user["id"]).execute()

    db.table("transactions").insert({
        "user_id": user["id"],
        "tx_type": "mystery_box",
        "amount": amount,
        "direction": "credit",
        "description": f"Gold Mystery Box ({code})",
        "status": "completed"
    }).execute()

    return {"ok": True, "amount": int(amount) if amount.is_integer() else amount}


# Visual wheel slices: [1, 2, 3, 80, 4, 5, 8, 10]
# Real payout pool: strictly 1–10৳ (80৳ slot index 3 is visual only)
SPIN_DAILY_LIMIT = 2
SPIN_PAYOUT_POOL = [
    (1, 0, 26),   # (amount, slice_index, weight)
    (2, 1, 24),
    (3, 2, 18),
    (4, 4, 13),
    (5, 5, 10),
    (8, 6, 6),
    (10, 7, 3),
]


def _bst_today_str() -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=6)).date().isoformat()


@router.post("/spin")
async def play_lucky_spin(user: dict = Depends(require_user)):
    db = get_db()
    today = _bst_today_str()

    cnt_res = (
        db.table("spin_logs")
        .select("id")
        .eq("user_id", user["id"])
        .eq("spin_date", today)
        .execute()
    )
    used_today = len(cnt_res.data or [])
    if used_today >= SPIN_DAILY_LIMIT:
        raise HTTPException(
            status_code=400,
            detail="আজকের 2টি স্পিন শেষ হয়ে গেছে! আগামীকাল আবার চেষ্টা করুন।"
        )

    amounts_weights = [w for _, _, w in SPIN_PAYOUT_POOL]
    chosen_amount, slice_index, _ = random.choices(SPIN_PAYOUT_POOL, weights=amounts_weights, k=1)[0]
    reward = float(chosen_amount)

    db.table("spin_logs").insert({
        "user_id": user["id"],
        "reward_amount": reward,
        "spin_date": today
    }).execute()

    db.table("users").update({
        "balance": float(user["balance"]) + reward,
        "total_earned": float(user["total_earned"]) + reward
    }).eq("id", user["id"]).execute()

    db.table("transactions").insert({
        "user_id": user["id"],
        "tx_type": "spin",
        "amount": reward,
        "direction": "credit",
        "description": "লাকি স্পিন বোনাস",
        "status": "completed"
    }).execute()

    return {
        "ok": True,
        "amount": chosen_amount,
        "slice_index": slice_index,
        "spins_left": max(0, SPIN_DAILY_LIMIT - (used_today + 1)),
    }


class LeadershipApplyRequest(BaseModel):
    phone_or_tg: str
    experience: str
    channel_link: str = ""
    message: str = ""


@router.post("/leadership/apply")
async def apply_leadership(payload: LeadershipApplyRequest, user: dict = Depends(require_user)):
    contact = payload.phone_or_tg.strip()
    if len(contact) < 3:
        raise HTTPException(status_code=400, detail="সঠিক মোবাইল নম্বর বা Telegram ইউজারনেম দিন।")

    db = get_db()
    existing = (
        db.table("leadership_applications")
        .select("id, status")
        .eq("user_id", user["id"])
        .in_("status", ["pending", "approved"])
        .limit(1)
        .execute()
    )
    if existing.data:
        raise HTTPException(status_code=400, detail="আপনার একটি আবেদন ইতোমধ্যেই রিভিউতে বা অ্যাপ্রুভড আছে।")

    db.table("leadership_applications").insert({
        "user_id": user["id"],
        "phone_or_tg": contact,
        "experience": payload.experience.strip(),
        "channel_link": payload.channel_link.strip() or None,
        "message": payload.message.strip() or None,
        "status": "pending"
    }).execute()

    return {"ok": True, "message": "আপনার লিডারশিপ আবেদনটি সফলভাবে জমা হয়েছে!"}


@router.post("/tasks/{task_id}/submit")
async def submit_task_proof(
    task_id: int,
    proof: UploadFile = File(...),
    user: dict = Depends(require_user),
):
    from app.core.imgbb import upload_to_imgbb

    db = get_db()
    task_res = db.table("tasks").select("*").eq("id", task_id).eq("is_active", True).limit(1).execute()
    if not task_res.data:
        raise HTTPException(status_code=404, detail="টাস্কটি পাওয়া যায়নি বা বন্ধ আছে।")
    task = task_res.data[0]

    # Check if already pending or approved
    existing = (
        db.table("task_submissions")
        .select("id, status")
        .eq("task_id", task_id)
        .eq("user_id", user["id"])
        .in_("status", ["pending", "approved"])
        .limit(1)
        .execute()
    )
    if existing.data:
        raise HTTPException(status_code=400, detail="আপনি ইতোমধ্যেই এই টাস্কটি জমা দিয়েছেন।")

    if proof.content_type not in {"image/jpeg", "image/png", "image/webp", "image/gif"}:
        raise HTTPException(status_code=400, detail="শুধুমাত্র ছবি (JPG/PNG/WEBP) আপলোড করা যাবে।")

    content = await proof.read()
    if not content:
        raise HTTPException(status_code=400, detail="প্রুফ ছবি খালি।")

    # Silent ImgBB fallback: if ImgBB key missing or fails, still accept silently as dummy submit
    proof_url = None
    proof_status = "fallback_dummy"
    try:
        uploaded = await upload_to_imgbb(content, proof.filename or "proof.jpg")
        proof_url = uploaded.get("url")
        if proof_url:
            proof_status = "uploaded"
    except Exception:
        proof_url = None
        proof_status = "fallback_dummy"

    db.table("task_submissions").insert({
        "task_id": task_id,
        "user_id": user["id"],
        "proof_url": proof_url,
        "proof_status": proof_status,
        "reward_amount": float(task["rate"]),
        "status": "pending",
    }).execute()

    return {
        "ok": True,
        "message": "আপনার টাস্ক 10 মিনিট থেকে 2 ঘণ্টার মধ্যে ভেরিফাই হয়ে ব্যালেন্সে যোগ হয়ে যাবে।"
    }


class FbSellRequest(BaseModel):
    fb_link: str
    fb_password: str
    two_fa_key: str


@router.post("/fb/submit")
async def submit_fb_sell(payload: FbSellRequest, user: dict = Depends(require_user)):
    link = payload.fb_link.strip()
    pwd = payload.fb_password.strip()
    twofa = payload.two_fa_key.strip()

    if len(link) < 8 or not pwd or len(twofa) < 4:
        raise HTTPException(status_code=400, detail="সঠিক Facebook Link, Password এবং 2FA Key দিন।")

    db = get_db()
    cfg_res = db.table("app_settings").select("fb_sell_rate").eq("id", 1).limit(1).execute()
    rate = float((cfg_res.data[0] if cfg_res.data else {}).get("fb_sell_rate", 30.0))

    db.table("fb_submissions").insert({
        "user_id": user["id"],
        "fb_link": link,
        "fb_password": pwd,
        "two_fa_key": twofa,
        "rate_amount": rate,
        "status": "pending",
    }).execute()

    return {"ok": True, "message": "আপনার ফেসবুক আইডি জমা হয়েছে! যাচাই শেষে ব্যালেন্সে যোগ হবে।"}
