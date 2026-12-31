import hashlib
from fastapi import Request
from user_agents import parse as parse_ua


def extract_real_device_info(request: Request, client_payload: dict | None = None) -> dict:
    """
    Browser Client Hints (Sec-CH-UA-Model), User-Agent, JS WebGL/Canvas fingerprint,
    এবং Cookie (iq_device_sig) ব্যবহার করে আসল ডিভাইসের নাম ও সিগনেচার বের করে।
    """
    client_payload = client_payload or {}
    ua_string = request.headers.get("user-agent", "")
    parsed_ua = parse_ua(ua_string)

    # 1. Real Device Model Extraction (Client Hints priority -> JS Hint -> UA Parse)
    ch_model = request.headers.get("sec-ch-ua-model", "").replace('"', "").strip()
    js_model = str(client_payload.get("device_model", "")).strip()

    ua_brand = parsed_ua.device.brand or ""
    ua_model = parsed_ua.device.model or ""
    os_family = parsed_ua.os.family or "UnknownOS"
    os_version = parsed_ua.os.version_string or ""

    real_model = ch_model or js_model or f"{ua_brand} {ua_model}".strip()
    if not real_model or real_model.lower() in ("generic smartphone", "other", "k"):
        real_model = f"{os_family} {os_version} ({parsed_ua.browser.family})".strip()

    normalized_device_name = " ".join(real_model.split())[:140]

    # 2. Cookie + Hardware Fingerprint Device ID
    cookie_sig = request.cookies.get("iq_device_sig", "").strip()
    js_fp = str(client_payload.get("device_fingerprint", "")).strip()
    screen_info = str(client_payload.get("screen_info", "")).strip()

    raw_sig = f"{cookie_sig}|{js_fp}|{normalized_device_name}|{os_family}|{screen_info}"
    device_id = hashlib.sha256(raw_sig.encode("utf-8")).hexdigest()

    client_ip = (
        request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        or request.headers.get("x-real-ip", "")
        or (request.client.host if request.client else "0.0.0.0")
    )

    return {
        "device_id": device_id,
        "device_name": normalized_device_name,
        "cookie_sig": cookie_sig,
        "ip": client_ip
    }


def is_same_device_for_refer(referrer: dict, new_device: dict) -> tuple[bool, str | None]:
    """
    রেফার করার সময় চেক করে রেফারকারী ও নতুন ইউজার একই ডিভাইস কিনা।
    একই ডিভাইস হলে (True, reason) রিটার্ন করবে -> একাউন্ট খুলবে, কিন্তু রেফার কাউন্ট হবে না।
    """
    ref_name = (referrer.get("signup_device_name") or "").strip().lower()
    new_name = (new_device.get("device_name") or "").strip().lower()

    ref_id = (referrer.get("signup_device_id") or "").strip()
    new_id = (new_device.get("device_id") or "").strip()

    if ref_id and new_id and ref_id == new_id:
        return True, "SAME_DEVICE_SIGNATURE"

    if ref_name and new_name and ref_name == new_name:
        return True, "SAME_DEVICE_NAME"

    return False, None
