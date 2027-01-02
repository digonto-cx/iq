from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel

from app.core.database import get_db
from app.core.security import require_admin

router = APIRouter()


class SettingsUpdate(BaseModel):
    scrolling_notice: str
    notice_active: bool
    normal_join_bonus: float
    refer_join_bonus: float
    referrer_bonus: float
    support_link: str = ""
    channel_link: str = ""
    tutorial_video_url: str = ""
    tg_bot_token: str = ""
    tg_channel_username: str = ""


class PaymentMethodCreate(BaseModel):
    method_name: str
    account_number: str
    account_type: str = "Personal"
    notice: Optional[str] = None
    is_active: bool = True


class MiningPkgToggle(BaseModel):
    is_active: bool
    price: float
    claim_amount: float
    claim_interval_hours: int


@router.post("/settings")
async def update_settings(payload: SettingsUpdate, admin: dict = Depends(require_admin)):
    db = get_db()
    db.table("app_settings").update(payload.model_dump()).eq("id", 1).execute()
    return {"ok": True, "message": "গ্লোবাল সেটিংস আপডেট হয়েছে।"}


@router.post("/payment-methods")
async def add_payment_method(payload: PaymentMethodCreate, admin: dict = Depends(require_admin)):
    db = get_db()
    data = payload.model_dump()
    if data["notice"] is not None and data["notice"].strip() == "":
        data["notice"] = None
    db.table("payment_methods").insert(data).execute()
    return {"ok": True, "message": "নতুন পেমেন্ট মাধ্যম যোগ হয়েছে।"}


@router.post("/payment-methods/{pm_id}/toggle")
async def toggle_payment_method(pm_id: str, admin: dict = Depends(require_admin)):
    db = get_db()
    res = db.table("payment_methods").select("is_active").eq("id", pm_id).limit(1).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="পাওয়া যায়নি")
    new_state = not res.data[0]["is_active"]
    db.table("payment_methods").update({"is_active": new_state}).eq("id", pm_id).execute()
    return {"ok": True, "is_active": new_state}


@router.post("/mining-packages/{pkg_id}")
async def update_mining_package(pkg_id: int, payload: MiningPkgToggle, admin: dict = Depends(require_admin)):
    db = get_db()
    db.table("mining_packages").update(payload.model_dump()).eq("id", pkg_id).execute()
    return {"ok": True, "message": "মাইনিং প্যাকেজ আপডেট হয়েছে।"}


@router.post("/mining-orders/{order_id}/{action}")
async def review_mining_order(order_id: str, action: str, admin: dict = Depends(require_admin)):
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Invalid action")

    db = get_db()
    order_res = (
        db.table("mining_orders")
        .select("*, mining_packages(*)")
        .eq("id", order_id)
        .eq("status", "pending")
        .limit(1)
        .execute()
    )
    if not order_res.data:
        raise HTTPException(status_code=404, detail="পেন্ডিং অর্ডার পাওয়া যায়নি।")

    order = order_res.data[0]
    pkg = order["mining_packages"]
    now = datetime.now(timezone.utc)

    if action == "approve":
        db.table("mining_orders").update({
            "status": "approved",
            "reviewed_at": now.isoformat()
        }).eq("id", order_id).execute()

        db.table("user_mining_plans").insert({
            "user_id": order["user_id"],
            "package_id": pkg["id"],
            "next_claim_at": now.isoformat(),
            "expires_at": (now + timedelta(days=pkg["duration_days"])).isoformat(),
            "status": "active"
        }).execute()
    else:
        db.table("mining_orders").update({
            "status": "rejected",
            "reviewed_at": now.isoformat()
        }).eq("id", order_id).execute()

    return {"ok": True, "message": f"অর্ডার {action} করা হয়েছে।"}


@router.post("/milestones/{claim_id}/{action}")
async def review_milestone_claim(claim_id: str, action: str, admin: dict = Depends(require_admin)):
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Invalid action")

    db = get_db()
    claim_res = (
        db.table("refer_milestone_claims")
        .select("*")
        .eq("id", claim_id)
        .eq("status", "pending")
        .limit(1)
        .execute()
    )
    if not claim_res.data:
        raise HTTPException(status_code=404, detail="পেন্ডিং ক্লেইম পাওয়া যায়নি।")

    claim = claim_res.data[0]
    now = datetime.now(timezone.utc)

    if action == "approve":
        user_res = db.table("users").select("balance, total_earned").eq("id", claim["user_id"]).limit(1).execute()
        if user_res.data:
            u = user_res.data[0]
            bonus = float(claim["bonus_amount"])
            db.table("users").update({
                "balance": float(u["balance"]) + bonus,
                "total_earned": float(u["total_earned"]) + bonus
            }).eq("id", claim["user_id"]).execute()

            db.table("transactions").insert({
                "user_id": claim["user_id"],
                "tx_type": "milestone_bonus",
                "amount": bonus,
                "direction": "credit",
                "description": f"{claim['milestone_target']} রেফার মাইলস্টোন বোনাস",
                "status": "completed"
            }).execute()

        db.table("refer_milestone_claims").update({
            "status": "approved",
            "reviewed_by": admin["id"],
            "reviewed_at": now.isoformat()
        }).eq("id", claim_id).execute()
    else:
        db.table("refer_milestone_claims").update({
            "status": "rejected",
            "reviewed_by": admin["id"],
            "reviewed_at": now.isoformat()
        }).eq("id", claim_id).execute()

    return {"ok": True, "message": f"মাইলস্টোন {action} সম্পন্ন হয়েছে।"}


class ImgBBKeyCreate(BaseModel):
    label: str = "ImgBB Key"
    api_key: str


@router.post("/imgbb-keys")
async def add_imgbb_key(payload: ImgBBKeyCreate, admin: dict = Depends(require_admin)):
    key = payload.api_key.strip()
    label = payload.label.strip() or "ImgBB Key"
    if len(key) < 12:
        raise HTTPException(status_code=400, detail="সঠিক ImgBB API Key দিন।")
    db = get_db()
    existing = db.table("imgbb_keys").select("id").eq("api_key", key).limit(1).execute()
    if existing.data:
        raise HTTPException(status_code=400, detail="এই API Key-টি আগেই যুক্ত করা আছে।")
    db.table("imgbb_keys").insert({"label": label, "api_key": key, "is_active": True}).execute()
    return {"ok": True, "message": "ImgBB API Key যুক্ত হয়েছে!"}


@router.post("/imgbb-keys/{key_id}/toggle")
async def toggle_imgbb_key(key_id: str, admin: dict = Depends(require_admin)):
    db = get_db()
    res = db.table("imgbb_keys").select("is_active").eq("id", key_id).limit(1).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Key পাওয়া যায়নি")
    new_state = not res.data[0]["is_active"]
    db.table("imgbb_keys").update({"is_active": new_state}).eq("id", key_id).execute()
    return {"ok": True, "is_active": new_state, "message": "Key স্ট্যাটাস আপডেট হয়েছে।"}


@router.delete("/imgbb-keys/{key_id}")
async def delete_imgbb_key(key_id: str, admin: dict = Depends(require_admin)):
    db = get_db()
    db.table("imgbb_keys").delete().eq("id", key_id).execute()
    return {"ok": True, "message": "ImgBB Key ডিলিট হয়েছে।"}


@router.post("/updates")
async def create_update_post(
    caption: str = Form(""),
    post_to_tg: bool = Form(True),
    image: UploadFile | None = File(None),
    admin: dict = Depends(require_admin),
):
    from app.core.imgbb import upload_to_imgbb
    from app.core.telegram_bot import post_to_telegram_channel

    caption_clean = caption.strip()
    image_url = None

    if image and image.filename:
        if image.content_type not in {"image/jpeg", "image/png", "image/webp", "image/gif"}:
            raise HTTPException(status_code=400, detail="শুধুমাত্র JPG, PNG, WEBP বা GIF ছবি আপলোড করা যাবে।")
        content = await image.read()
        if len(content) > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="ছবির সাইজ সর্বোচ্চ 5 MB হতে পারবে।")
        if content:
            uploaded = await upload_to_imgbb(content, image.filename)
            image_url = uploaded["url"]

    if not caption_clean and not image_url:
        raise HTTPException(status_code=400, detail="কমপক্ষে একটি ছবি অথবা ক্যাপশন দিন।")

    db = get_db()
    tg_posted = False
    tg_message_id = None
    tg_note = ""

    if post_to_tg:
        cfg_res = db.table("app_settings").select("tg_bot_token, tg_channel_username").eq("id", 1).limit(1).execute()
        cfg = cfg_res.data[0] if cfg_res.data else {}
        tg_res = await post_to_telegram_channel(
            cfg.get("tg_bot_token"),
            cfg.get("tg_channel_username"),
            caption_clean,
            image_url,
        )
        tg_posted = bool(tg_res.get("sent"))
        tg_message_id = tg_res.get("message_id")
        if tg_posted:
            tg_note = " এবং Telegram চ্যানেলে অটো পোস্ট হয়েছে!"
        elif tg_res.get("reason") == "NOT_CONFIGURED":
            tg_note = " (Telegram বট সেট করা হলে চ্যানেলেও অটো যাবে)"
        else:
            tg_note = f" (TG স্কিপড: {tg_res.get('reason')})"

    db.table("app_updates").insert({
        "caption": caption_clean,
        "description": caption_clean,
        "title": "আপডেট",
        "version": "1.0",
        "image_url": image_url,
        "tg_posted": tg_posted,
        "tg_message_id": tg_message_id,
        "is_published": True,
    }).execute()

    return {"ok": True, "message": "আপডেট পোস্ট প্রকাশিত হয়েছে" + tg_note}


@router.delete("/updates/{update_id}")
async def delete_update_post(update_id: int, admin: dict = Depends(require_admin)):
    db = get_db()
    db.table("app_updates").delete().eq("id", update_id).execute()
    return {"ok": True, "message": "পোস্ট ডিলিট হয়েছে।"}


class MysteryBoxCreate(BaseModel):
    title: str = "Gold Mystery Box"
    secret_code: str
    reward_amount: float
    max_winners: int = 10


@router.post("/mystery-boxes")
async def create_mystery_box(payload: MysteryBoxCreate, admin: dict = Depends(require_admin)):
    code = payload.secret_code.strip().upper()
    if len(code) < 3 or payload.reward_amount <= 0 or payload.max_winners < 1:
        raise HTTPException(status_code=400, detail="সঠিক কোড, পরিমাণ ও ইউজার সংখ্যা দিন।")
    db = get_db()
    dup = db.table("mystery_boxes").select("id").eq("secret_code", code).limit(1).execute()
    if dup.data:
        raise HTTPException(status_code=400, detail="এই কোডটি আগেই তৈরি করা আছে।")
    db.table("mystery_boxes").insert({
        "title": payload.title.strip() or "Gold Mystery Box",
        "secret_code": code,
        "reward_amount": float(payload.reward_amount),
        "max_winners": int(payload.max_winners),
        "is_active": True
    }).execute()
    return {"ok": True, "message": f"Gold Box কোড ({code}) তৈরি হয়েছে!"}


@router.post("/mystery-boxes/{box_id}/toggle")
async def toggle_mystery_box(box_id: str, admin: dict = Depends(require_admin)):
    db = get_db()
    r = db.table("mystery_boxes").select("is_active").eq("id", box_id).limit(1).execute()
    if not r.data:
        raise HTTPException(status_code=404, detail="পাওয়া যায়নি")
    ns = not r.data[0]["is_active"]
    db.table("mystery_boxes").update({"is_active": ns}).eq("id", box_id).execute()
    return {"ok": True, "is_active": ns, "message": "স্ট্যাটাস আপডেট হয়েছে।"}


@router.delete("/mystery-boxes/{box_id}")
async def delete_mystery_box(box_id: str, admin: dict = Depends(require_admin)):
    get_db().table("mystery_boxes").delete().eq("id", box_id).execute()
    return {"ok": True, "message": "বক্স ডিলিট হয়েছে।"}


@router.post("/leadership/{app_id}/{action}")
async def review_leadership(app_id: str, action: str, admin: dict = Depends(require_admin)):
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Invalid action")
    status_val = "approved" if action == "approve" else "rejected"
    get_db().table("leadership_applications").update({"status": status_val}).eq("id", app_id).execute()
    return {"ok": True, "message": f"লিডারশিপ আবেদন {status_val} হয়েছে।"}


class TaskPayload(BaseModel):
    title: str
    category: str
    description: str
    rate: float
    task_link: str


@router.post("/tasks")
async def create_task(payload: TaskPayload, admin: dict = Depends(require_admin)):
    if payload.category not in ("website", "yt", "fb", "tg", "ig", "tiktok"):
        raise HTTPException(status_code=400, detail="সঠিক Category নির্বাচন করুন।")
    if payload.rate <= 0:
        raise HTTPException(status_code=400, detail="সঠিক Rate দিন।")
    get_db().table("tasks").insert({
        "title": payload.title.strip(),
        "category": payload.category,
        "description": payload.description.strip(),
        "rate": float(payload.rate),
        "task_link": payload.task_link.strip(),
        "is_active": True
    }).execute()
    return {"ok": True, "message": "নতুন টাস্ক যুক্ত হয়েছে!"}


@router.put("/tasks/{task_id}")
async def update_task(task_id: int, payload: TaskPayload, admin: dict = Depends(require_admin)):
    if payload.category not in ("website", "yt", "fb", "tg", "ig", "tiktok"):
        raise HTTPException(status_code=400, detail="সঠিক Category নির্বাচন করুন।")
    get_db().table("tasks").update({
        "title": payload.title.strip(),
        "category": payload.category,
        "description": payload.description.strip(),
        "rate": float(payload.rate),
        "task_link": payload.task_link.strip(),
    }).eq("id", task_id).execute()
    return {"ok": True, "message": "টাস্ক আপডেট হয়েছে!"}


@router.post("/tasks/{task_id}/toggle")
async def toggle_task(task_id: int, admin: dict = Depends(require_admin)):
    db = get_db()
    r = db.table("tasks").select("is_active").eq("id", task_id).limit(1).execute()
    if not r.data:
        raise HTTPException(status_code=404, detail="টাস্ক পাওয়া যায়নি")
    ns = not r.data[0]["is_active"]
    db.table("tasks").update({"is_active": ns}).eq("id", task_id).execute()
    return {"ok": True, "message": "টাস্ক স্ট্যাটাস আপডেট হয়েছে।"}


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int, admin: dict = Depends(require_admin)):
    get_db().table("tasks").delete().eq("id", task_id).execute()
    return {"ok": True, "message": "টাস্ক ডিলিট হয়েছে।"}


@router.post("/task-submissions/bulk-approve")
async def bulk_approve_task_submissions(admin: dict = Depends(require_admin)):
    import random
    db = get_db()
    subs = (
        db.table("task_submissions")
        .select("*, tasks(title)")
        .eq("status", "pending")
        .execute().data or []
    )
    if not subs:
        raise HTTPException(status_code=400, detail="কোনো পেন্ডিং সাবমিশন নেই।")

    total = len(subs)
    now = datetime.now(timezone.utc).isoformat()

    # Exact 1% auto-reject selection (when >= 100 items -> exact round(1%); otherwise 1% chance per item)
    reject_ids = set()
    if total >= 100:
        reject_count = max(1, round(total * 0.01))
        reject_ids = {s["id"] for s in random.sample(subs, reject_count)}
    else:
        for s in subs:
            if random.random() < 0.01:
                reject_ids.add(s["id"])

    approved_count = 0
    rejected_count = 0
    user_cache = {}

    for sub in subs:
        sid = sub["id"]
        if sid in reject_ids:
            db.table("task_submissions").update({"status": "rejected", "reviewed_at": now}).eq("id", sid).execute()
            rejected_count += 1
            continue

        uid = sub["user_id"]
        if uid not in user_cache:
            u_res = db.table("users").select("balance, total_earned").eq("id", uid).limit(1).execute()
            if u_res.data:
                user_cache[uid] = {
                    "balance": float(u_res.data[0]["balance"]),
                    "total_earned": float(u_res.data[0]["total_earned"]),
                }
        if uid in user_cache:
            amt = float(sub["reward_amount"])
            user_cache[uid]["balance"] += amt
            user_cache[uid]["total_earned"] += amt
            db.table("users").update(user_cache[uid]).eq("id", uid).execute()
            t_title = (sub.get("tasks") or {}).get("title") or "Task"
            db.table("transactions").insert({
                "user_id": uid,
                "tx_type": "task",
                "amount": amt,
                "direction": "credit",
                "description": f"টাস্ক সম্পন্ন: {t_title}",
                "status": "completed",
            }).execute()

        db.table("task_submissions").update({"status": "approved", "reviewed_at": now}).eq("id", sid).execute()
        approved_count += 1

    return {
        "ok": True,
        "approved": approved_count,
        "rejected": rejected_count,
        "message": f"{approved_count}টি Approved এবং {rejected_count}টি (1%) Auto Rejected হয়েছে!"
    }


@router.post("/task-submissions/bulk-approve-newbies")
async def bulk_approve_newbie_submissions(admin: dict = Depends(require_admin)):
    db = get_db()
    all_subs = (
        db.table("task_submissions")
        .select("*, tasks(title)")
        .order("created_at", desc=False)
        .execute().data or []
    )
    user_seen = {}
    newbie_pending = []
    for s in all_subs:
        uid = s["user_id"]
        user_seen[uid] = user_seen.get(uid, 0) + 1
        if user_seen[uid] <= 2 and s.get("status") == "pending":
            newbie_pending.append(s)

    if not newbie_pending:
        raise HTTPException(status_code=400, detail="কোনো পেন্ডিং নিউবি সাবমিশন নেই।")

    now = datetime.now(timezone.utc).isoformat()
    user_cache = {}
    approved_count = 0

    for sub in newbie_pending:
        uid = sub["user_id"]
        if uid not in user_cache:
            u_res = db.table("users").select("balance, total_earned").eq("id", uid).limit(1).execute()
            if u_res.data:
                user_cache[uid] = {
                    "balance": float(u_res.data[0]["balance"]),
                    "total_earned": float(u_res.data[0]["total_earned"]),
                }
        if uid in user_cache:
            amt = float(sub["reward_amount"])
            user_cache[uid]["balance"] += amt
            user_cache[uid]["total_earned"] += amt
            db.table("users").update(user_cache[uid]).eq("id", uid).execute()
            t_title = (sub.get("tasks") or {}).get("title") or "Task"
            db.table("transactions").insert({
                "user_id": uid,
                "tx_type": "task",
                "amount": amt,
                "direction": "credit",
                "description": f"টাস্ক সম্পন্ন: {t_title}",
                "status": "completed",
            }).execute()
        db.table("task_submissions").update({"status": "approved", "reviewed_at": now}).eq("id", sub["id"]).execute()
        approved_count += 1

    return {"ok": True, "message": f"নতুন ইউজারদের {approved_count}টি প্রথম/দ্বিতীয় টাস্ক Instant Approved হয়েছে!"}


@router.post("/task-submissions/{sub_id}/{action}")
async def review_task_submission(sub_id: str, action: str, admin: dict = Depends(require_admin)):
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Invalid action")
    db = get_db()
    s_res = db.table("task_submissions").select("*, tasks(title)").eq("id", sub_id).eq("status", "pending").limit(1).execute()
    if not s_res.data:
        raise HTTPException(status_code=404, detail="পেন্ডিং সাবমিশন পাওয়া যায়নি।")
    sub = s_res.data[0]
    now = datetime.now(timezone.utc).isoformat()

    if action == "approve":
        u_res = db.table("users").select("balance, total_earned").eq("id", sub["user_id"]).limit(1).execute()
        if u_res.data:
            u = u_res.data[0]
            amt = float(sub["reward_amount"])
            db.table("users").update({
                "balance": float(u["balance"]) + amt,
                "total_earned": float(u["total_earned"]) + amt
            }).eq("id", sub["user_id"]).execute()
            t_title = (sub.get("tasks") or {}).get("title") or "Task"
            db.table("transactions").insert({
                "user_id": sub["user_id"],
                "tx_type": "task",
                "amount": amt,
                "direction": "credit",
                "description": f"টাস্ক সম্পন্ন: {t_title}",
                "status": "completed"
            }).execute()
        db.table("task_submissions").update({"status": "approved", "reviewed_at": now}).eq("id", sub_id).execute()
    else:
        db.table("task_submissions").update({"status": "rejected", "reviewed_at": now}).eq("id", sub_id).execute()
    return {"ok": True, "message": f"সাবমিশন {action} হয়েছে।"}


@router.post("/withdrawals/{w_id}/{action}")
async def review_withdrawal(w_id: str, action: str, admin: dict = Depends(require_admin)):
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Invalid action")
    db = get_db()
    w_res = db.table("withdrawals").select("*").eq("id", w_id).eq("status", "pending").limit(1).execute()
    if not w_res.data:
        raise HTTPException(status_code=404, detail="পেন্ডিং উইথড্র পাওয়া যায়নি।")
    w = w_res.data[0]
    now = datetime.now(timezone.utc).isoformat()

    if action == "approve":
        db.table("withdrawals").update({"status": "paid", "processed_at": now}).eq("id", w_id).execute()
        return {"ok": True, "message": "উইথড্র পেইড মার্ক করা হয়েছে!"}
    else:
        db.table("withdrawals").update({"status": "rejected", "processed_at": now}).eq("id", w_id).execute()
        u_res = db.table("users").select("balance").eq("id", w["user_id"]).limit(1).execute()
        if u_res.data:
            amt = float(w["amount"])
            db.table("users").update({"balance": float(u_res.data[0]["balance"]) + amt}).eq("id", w["user_id"]).execute()
            db.table("transactions").insert({
                "user_id": w["user_id"],
                "tx_type": "refund",
                "amount": amt,
                "direction": "credit",
                "description": f"উইথড্র রিজেক্ট রিফান্ড ({w['method']})",
                "status": "completed"
            }).execute()
        return {"ok": True, "message": "উইথড্র রিজেক্ট ও টাকা রিফান্ড করা হয়েছে।"}


class FbRateUpdate(BaseModel):
    rate: float


@router.post("/fb/rate")
async def update_fb_rate(payload: FbRateUpdate, admin: dict = Depends(require_admin)):
    if payload.rate <= 0:
        raise HTTPException(status_code=400, detail="সঠিক রেট দিন।")
    get_db().table("app_settings").update({"fb_sell_rate": float(payload.rate)}).eq("id", 1).execute()
    return {"ok": True, "message": f"নতুন FB রেট {int(payload.rate)}৳ সেট হয়েছে!"}


@router.post("/fb/{fb_id}/{action}")
async def review_fb_submission(fb_id: str, action: str, admin: dict = Depends(require_admin)):
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Invalid action")
    db = get_db()
    r = db.table("fb_submissions").select("*").eq("id", fb_id).eq("status", "pending").limit(1).execute()
    if not r.data:
        raise HTTPException(status_code=404, detail="পেন্ডিং আইডি পাওয়া যায়নি।")
    item = r.data[0]
    now = datetime.now(timezone.utc).isoformat()

    if action == "approve":
        u_res = db.table("users").select("balance, total_earned").eq("id", item["user_id"]).limit(1).execute()
        if u_res.data:
            u = u_res.data[0]
            amt = float(item["rate_amount"])
            db.table("users").update({
                "balance": float(u["balance"]) + amt,
                "total_earned": float(u["total_earned"]) + amt
            }).eq("id", item["user_id"]).execute()
            db.table("transactions").insert({
                "user_id": item["user_id"],
                "tx_type": "fb_sell",
                "amount": amt,
                "direction": "credit",
                "description": "FB আইডি সেল অনুমোদিত",
                "status": "completed"
            }).execute()
        db.table("fb_submissions").update({"status": "approved", "reviewed_at": now}).eq("id", fb_id).execute()
        return {"ok": True, "message": "FB আইডি অ্যাপ্রুভ ও টাকা যোগ হয়েছে!"}
    else:
        db.table("fb_submissions").update({"status": "rejected", "reviewed_at": now}).eq("id", fb_id).execute()
        return {"ok": True, "message": "FB আইডি রিজেক্ট হয়েছে।"}


class MiningMasterUpdate(BaseModel):
    mining_buy_enabled: bool
    mining_buy_notice: str = ""


@router.post("/mining-master")
async def update_mining_master(payload: MiningMasterUpdate, admin: dict = Depends(require_admin)):
    get_db().table("app_settings").update({
        "mining_buy_enabled": bool(payload.mining_buy_enabled),
        "mining_buy_notice": payload.mining_buy_notice.strip()
    }).eq("id", 1).execute()
    state_lbl = "চালু" if payload.mining_buy_enabled else "বন্ধ"
    return {"ok": True, "message": f"মাইনিং ক্রয় মাস্টার সুইচ {state_lbl} করা হয়েছে!"}


class AdminBalancePayload(BaseModel):
    mode: str = "credit"   # "credit" | "debit"
    amount: float
    note: str = ""


@router.post("/users/{user_id}/balance")
async def admin_adjust_balance(user_id: str, payload: AdminBalancePayload, admin: dict = Depends(require_admin)):
    if payload.mode not in ("credit", "debit") or payload.amount <= 0:
        raise HTTPException(status_code=400, detail="সঠিক পরিমাণ দিন।")
    db = get_db()
    u_res = db.table("users").select("balance, total_earned").eq("id", user_id).limit(1).execute()
    if not u_res.data:
        raise HTTPException(status_code=404, detail="ইউজার পাওয়া যায়নি।")
    u = u_res.data[0]
    cur_bal = float(u["balance"])
    cur_tot = float(u["total_earned"])
    amt = float(payload.amount)

    if payload.mode == "credit":
        new_bal = cur_bal + amt
        new_tot = cur_tot + amt
        desc = payload.note.strip() or "অ্যাডমিন বোনাস অ্যাড"
        msg = f"+{amt:g}৳ যোগ হয়েছে! নতুন ব্যালেন্স: {new_bal:.2f}৳"
    else:
        new_bal = max(0.0, cur_bal - amt)
        new_tot = cur_tot
        desc = payload.note.strip() or "অ্যাডমিন ব্যালেন্স সমন্বয়"
        msg = f"-{amt:g}৳ বিয়োগ হয়েছে! নতুন ব্যালেন্স: {new_bal:.2f}৳"

    db.table("users").update({"balance": new_bal, "total_earned": new_tot}).eq("id", user_id).execute()
    db.table("transactions").insert({
        "user_id": user_id,
        "tx_type": "admin_adjust",
        "amount": amt,
        "direction": payload.mode,
        "description": desc,
        "status": "completed"
    }).execute()
    return {"ok": True, "message": msg}


@router.post("/users/{user_id}/toggle-ban")
async def admin_toggle_ban(user_id: str, admin: dict = Depends(require_admin)):
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="নিজের অ্যাডমিন একাউন্ট ব্যান করা যাবে না।")
    db = get_db()
    u_res = db.table("users").select("is_active").eq("id", user_id).limit(1).execute()
    if not u_res.data:
        raise HTTPException(status_code=404, detail="ইউজার পাওয়া যায়নি।")
    new_state = not bool(u_res.data[0].get("is_active", True))
    db.table("users").update({"is_active": new_state}).eq("id", user_id).execute()
    lbl = "Unban (সক্রিয়)" if new_state else "Ban"
    return {"ok": True, "is_active": new_state, "message": f"ইউজার {lbl} করা হয়েছে।"}


@router.delete("/users/{user_id}")
async def admin_delete_user(user_id: str, admin: dict = Depends(require_admin)):
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="নিজের অ্যাডমিন একাউন্ট ডিলিট করা যাবে না।")
    get_db().table("users").delete().eq("id", user_id).execute()
    return {"ok": True, "message": "ইউজার ডিলিট করা হয়েছে।"}
