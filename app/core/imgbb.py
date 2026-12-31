import base64
from datetime import datetime, timezone
import httpx
from fastapi import HTTPException

from app.core.database import get_db

IMGBB_ENDPOINT = "https://api.imgbb.com/1/upload"


async def upload_to_imgbb(image_bytes: bytes, filename: str = "upload.jpg") -> dict:
    """
    Least-Used Load Balancing + Automatic Failover across all active ImgBB API keys.
    """
    db = get_db()
    res = (
        db.table("imgbb_keys")
        .select("*")
        .eq("is_active", True)
        .order("usage_count", desc=False)
        .order("last_used_at", desc=False, nullsfirst=True)
        .execute()
    )
    keys = res.data or []
    if not keys:
        raise HTTPException(
            status_code=503,
            detail="অ্যাডমিন প্যানেলে এখনো কোনো সক্রিয় ImgBB API Key যুক্ত করা হয়নি।"
        )

    b64_image = base64.b64encode(image_bytes).decode("utf-8")
    last_err = "Unknown upload error"

    async with httpx.AsyncClient(timeout=25.0) as client:
        for key_row in keys:
            api_key = key_row["api_key"].strip()
            key_id = key_row["id"]
            now_iso = datetime.now(timezone.utc).isoformat()

            try:
                resp = await client.post(
                    IMGBB_ENDPOINT,
                    params={"key": api_key},
                    data={"image": b64_image, "name": filename.rsplit(".", 1)[0][:40]},
                )
                payload = resp.json()

                if resp.status_code == 200 and payload.get("success"):
                    data = payload["data"]
                    db.table("imgbb_keys").update({
                        "usage_count": int(key_row.get("usage_count", 0)) + 1,
                        "last_used_at": now_iso,
                        "last_error": None,
                    }).eq("id", key_id).execute()

                    return {
                        "url": data.get("display_url") or data.get("url"),
                        "thumb_url": (data.get("thumb") or {}).get("url") or data.get("url"),
                        "delete_url": data.get("delete_url"),
                        "key_label": key_row.get("label", "Key"),
                    }
                else:
                    err_msg = (payload.get("error") or {}).get("message") or f"HTTP {resp.status_code}"
                    last_err = err_msg
                    db.table("imgbb_keys").update({
                        "fail_count": int(key_row.get("fail_count", 0)) + 1,
                        "last_error": str(err_msg)[:200],
                        "last_used_at": now_iso,
                    }).eq("id", key_id).execute()
            except Exception as exc:
                last_err = str(exc)[:200]
                db.table("imgbb_keys").update({
                    "fail_count": int(key_row.get("fail_count", 0)) + 1,
                    "last_error": last_err,
                    "last_used_at": now_iso,
                }).eq("id", key_id).execute()

    raise HTTPException(
        status_code=502,
        detail=f"সবগুলো ImgBB Key দিয়ে আপলোড ব্যর্থ হয়েছে: {last_err}"
    )
