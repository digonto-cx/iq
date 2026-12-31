import hashlib
from fastapi import Request
from user_agents import parse as parse_ua

GENERIC_NAMES = {"k", "generic smartphone", "generic", "other", "unknown", "android", "android 10"}


def _is_specific_model(name: str) -> bool:
    n = (name or "").strip().lower()
    if not n or len(n) < 3:
        return False
    if n in GENERIC_NAMES:
        return False
    if n.startswith("android ") and "(" in n:
        return False
    if n.startswith("android •"):
        return False
    return True


def extract_real_device_info(request: Request, client_payload: dict | None = None) -> dict:
    client_payload = client_payload or {}
    ua_string = request.headers.get("user-agent", "")
    parsed_ua = parse_ua(ua_string)

    # 1. Real model priority: Client Hint Header -> JS High-Entropy Hint -> UA Parse
    ch_model = request.headers.get("sec-ch-ua-model", "").replace('"', "").strip()
    js_model = str(client_payload.get("device_model", "")).strip()
    gpu_name = str(client_payload.get("gpu_renderer", "")).strip()

    ua_brand = (parsed_ua.device.brand or "").strip()
    ua_model = (parsed_ua.device.model or "").strip()
    if ua_model.lower() in GENERIC_NAMES:
        ua_model = ""
    ua_combined = f"{ua_brand} {ua_model}".strip()

    os_family = parsed_ua.os.family or "Android"
    real_model = ch_model or js_model or ua_combined

    if not real_model or real_model.lower() in GENERIC_NAMES:
        # HTTP-তে Chrome মডেল লুকালে "Android K" না দেখিয়ে GPU নাম দেখাবে
        if gpu_name:
            real_model = f"{os_family} • {gpu_name}"
        else:
            real_model = f"{os_family} ({parsed_ua.browser.family})"

    normalized_device_name = " ".join(real_model.split())[:140]

    # 2. Strongest Device ID: Cookie + LocalStorage Token + Hardware Fingerprint
    cookie_sig = request.cookies.get("iq_device_sig", "").strip()
    ls_token = str(client_payload.get("persistent_token", "")).strip()
    token = cookie_sig or ls_token
    js_fp = str(client_payload.get("device_fingerprint", "")).strip()
    screen_info = str(client_payload.get("screen_info", "")).strip()

    raw_sig = f"{token}|{js_fp}|{screen_info}"
    device_id = hashlib.sha256(raw_sig.encode("utf-8")).hexdigest()

    client_ip = (
        request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        or request.headers.get("x-real-ip", "")
        or (request.client.host if request.client else "0.0.0.0")
    )

    return {
        "device_id": device_id,
        "device_name": normalized_device_name,
        "cookie_sig": token,
        "ip": client_ip
    }


def is_same_device_for_refer(referrer: dict, new_device: dict) -> tuple[bool, str | None]:
    """
    ১. আগে device_id (Cookie + LocalStorage + GPU/Screen Fingerprint) চেক করবে।
    ২. device_name তখনই চেক করবে যখন সেটি সত্যিকারের ফোনের মডেল (generic fallback নয়)।
    """
    ref_id = (referrer.get("signup_device_id") or "").strip()
    new_id = (new_device.get("device_id") or "").strip()
    if ref_id and new_id and ref_id == new_id:
        return True, "SAME_DEVICE_SIGNATURE"

    ref_name = (referrer.get("signup_device_name") or "").strip()
    new_name = (new_device.get("device_name") or "").strip()
    if _is_specific_model(ref_name) and _is_specific_model(new_name):
        if ref_name.lower() == new_name.lower():
            return True, "SAME_DEVICE_MODEL"

    return False, None
