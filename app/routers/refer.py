from fastapi import APIRouter, Depends, HTTPException

from app.core.database import get_db
from app.core.security import require_user

router = APIRouter()


@router.post("/milestone/{target}")
async def claim_refer_milestone(target: int, user: dict = Depends(require_user)):
    if target not in (50, 100):
        raise HTTPException(status_code=400, detail="অবৈধ মাইলস্টোন।")

    db = get_db()
    valid_count = int(user.get("valid_refer_count", 0))
    if valid_count < target:
        raise HTTPException(
            status_code=400,
            detail=f"এই বোনাস ক্লেইম করতে কমপক্ষে {target} টি ভ্যালিড রেফার প্রয়োজন।"
        )

    existing = (
        db.table("refer_milestone_claims")
        .select("id, status")
        .eq("user_id", user["id"])
        .eq("milestone_target", target)
        .limit(1)
        .execute()
    )
    if existing.data:
        raise HTTPException(status_code=400, detail="আপনি ইতোমধ্যেই এই মাইলস্টোনটির জন্য আবেদন করেছেন।")

    cfg_res = db.table("app_settings").select("*").eq("id", 1).limit(1).execute()
    cfg = cfg_res.data[0] if cfg_res.data else {}
    bonus = float(cfg.get("milestone_50_bonus", 500.0)) if target == 50 else float(cfg.get("milestone_100_bonus", 1200.0))

    db.table("refer_milestone_claims").insert({
        "user_id": user["id"],
        "milestone_target": target,
        "bonus_amount": bonus,
        "status": "pending"
    }).execute()

    return {
        "ok": True,
        "message": f"{int(bonus)}৳ বোনাস রিকোয়েস্ট জমা হয়েছে। অ্যাডমিন রিভিউয়ের পর ব্যালেন্সে যোগ হবে।"
    }
