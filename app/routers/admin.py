from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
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
