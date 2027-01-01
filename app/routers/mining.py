from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.database import get_db
from app.core.security import require_user

router = APIRouter()


class CheckoutRequest(BaseModel):
    package_id: int
    payment_method_id: str
    sender_number: str
    trx_id: str


@router.post("/claim/{plan_id}")
async def claim_mining(plan_id: str, user: dict = Depends(require_user)):
    db = get_db()
    plan_res = (
        db.table("user_mining_plans")
        .select("*, mining_packages(*)")
        .eq("id", plan_id)
        .eq("user_id", user["id"])
        .eq("status", "active")
        .limit(1)
        .execute()
    )
    if not plan_res.data:
        raise HTTPException(status_code=404, detail="সক্রিয় মাইনিং প্ল্যান পাওয়া যায়নি।")

    plan = plan_res.data[0]
    pkg = plan["mining_packages"]
    if not pkg or not pkg.get("is_active", True):
        raise HTTPException(status_code=400, detail="এই প্যাকেজটি বর্তমানে বন্ধ রয়েছে।")

    now = datetime.now(timezone.utc)
    next_claim_at = datetime.fromisoformat(plan["next_claim_at"].replace("Z", "+00:00"))
    if now < next_claim_at:
        raise HTTPException(status_code=400, detail="এখনও ক্লেইম করার সময় হয়নি।")

    if plan.get("expires_at"):
        expires_at = datetime.fromisoformat(plan["expires_at"].replace("Z", "+00:00"))
        if now > expires_at:
            db.table("user_mining_plans").update({"status": "expired"}).eq("id", plan_id).execute()
            raise HTTPException(status_code=400, detail="প্যাকেজটির মেয়াদ শেষ হয়ে গেছে।")

    claim_amount = float(pkg["claim_amount"])
    interval_hours = int(pkg["claim_interval_hours"])
    next_time = now + timedelta(hours=interval_hours)

    # Update plan timer
    db.table("user_mining_plans").update({
        "last_claimed_at": now.isoformat(),
        "next_claim_at": next_time.isoformat()
    }).eq("id", plan_id).execute()

    # Credit User Balance
    new_balance = float(user["balance"]) + claim_amount
    new_mining = float(user["mining_balance"]) + claim_amount
    new_total = float(user["total_earned"]) + claim_amount

    db.table("users").update({
        "balance": new_balance,
        "mining_balance": new_mining,
        "total_earned": new_total
    }).eq("id", user["id"]).execute()

    db.table("transactions").insert({
        "user_id": user["id"],
        "tx_type": "mining_claim",
        "amount": claim_amount,
        "direction": "credit",
        "description": f"{pkg['name']} মাইনিং ক্লেইম",
        "status": "completed"
    }).execute()

    return {
        "ok": True,
        "amount": claim_amount,
        "next_claim_at": next_time.isoformat()
    }


@router.post("/checkout")
async def purchase_mining_package(payload: CheckoutRequest, user: dict = Depends(require_user)):
    db = get_db()

    cfg_res = db.table("app_settings").select("mining_buy_enabled, mining_buy_notice").eq("id", 1).limit(1).execute()
    cfg = cfg_res.data[0] if cfg_res.data else {}
    if not cfg.get("mining_buy_enabled", True):
        notice = (cfg.get("mining_buy_notice") or "নতুন মাইনিং প্যাকেজ ক্রয় সাময়িকভাবে বন্ধ আছে।").strip()
        raise HTTPException(status_code=403, detail=notice)

    pkg_res = (
        db.table("mining_packages")
        .select("*")
        .eq("id", payload.package_id)
        .eq("is_active", True)
        .limit(1)
        .execute()
    )
    if not pkg_res.data:
        raise HTTPException(status_code=404, detail="প্যাকেজটি পাওয়া যায়নি বা বন্ধ আছে।")

    pkg = pkg_res.data[0]
    if pkg["is_free"]:
        raise HTTPException(status_code=400, detail="ফ্রি প্যাকেজ কেনার প্রয়োজন নেই।")

    pm_res = (
        db.table("payment_methods")
        .select("*")
        .eq("id", payload.payment_method_id)
        .eq("is_active", True)
        .limit(1)
        .execute()
    )
    if not pm_res.data:
        raise HTTPException(status_code=400, detail="নির্বাচিত পেমেন্ট মাধ্যমটি সক্রিয় নয়।")

    sender = payload.sender_number.strip()
    trx = payload.trx_id.strip()
    if len(sender) < 10 or len(trx) < 4:
        raise HTTPException(status_code=400, detail="সঠিক সেন্ডার নম্বর এবং TrxID দিন।")

    db.table("mining_orders").insert({
        "user_id": user["id"],
        "package_id": pkg["id"],
        "payment_method_id": payload.payment_method_id,
        "amount": pkg["price"],
        "sender_number": sender,
        "trx_id": trx,
        "status": "pending"
    }).execute()

    return {"ok": True, "message": "আপনার অর্ডার জমা হয়েছে। অ্যাডমিন যাচাই করে দ্রুত অ্যাক্টিভ করবেন।"}
