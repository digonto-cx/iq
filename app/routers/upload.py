from fastapi import APIRouter, Depends, UploadFile, File, HTTPException

from app.core.database import get_db
from app.core.security import require_user
from app.core.imgbb import upload_to_imgbb

router = APIRouter()
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


async def _validate_and_upload(file: UploadFile) -> dict:
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=400, detail="শুধুমাত্র JPG, PNG, WEBP বা GIF ছবি আপলোড করা যাবে।")
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="খালি ফাইল আপলোড করা যাবে না।")
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="ছবির সাইজ সর্বোচ্চ 5 MB হতে পারবে।")
    return await upload_to_imgbb(content, file.filename or "image.jpg")


@router.post("/image")
async def upload_generic_image(file: UploadFile = File(...), user: dict = Depends(require_user)):
    result = await _validate_and_upload(file)
    return {"ok": True, **result}


@router.post("/profile-avatar")
async def upload_profile_avatar(file: UploadFile = File(...), user: dict = Depends(require_user)):
    result = await _validate_and_upload(file)
    db = get_db()
    db.table("users").update({"avatar_url": result["url"]}).eq("id", user["id"]).execute()
    return {"ok": True, "url": result["url"], "message": "প্রোফাইল ছবি আপডেট হয়েছে!"}


@router.post("/profile-cover")
async def upload_profile_cover(file: UploadFile = File(...), user: dict = Depends(require_user)):
    result = await _validate_and_upload(file)
    db = get_db()
    db.table("users").update({"cover_url": result["url"]}).eq("id", user["id"]).execute()
    return {"ok": True, "url": result["url"], "message": "কভার ছবি আপডেট হয়েছে!"}
