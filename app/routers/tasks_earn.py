from fastapi import APIRouter, Depends, HTTPException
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

    valid_refers = int(user.get("valid_refer_count", 0))
    if valid_refers < MIN_REQUIRED_REFERS:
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
