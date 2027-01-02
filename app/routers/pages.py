from datetime import datetime, timezone
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.core.database import get_db
from app.core.security import get_current_user_optional

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def _get_settings(db):
    res = db.table("app_settings").select("*").eq("id", 1).limit(1).execute()
    return res.data[0] if res.data else {}


def _mask_display_name(name: str) -> str:
    n = (name or "Member").strip()
    if n.isascii():
        if len(n) <= 2:
            return n[0] + "***"
        return n[:2] + "***" + n[-1]
    parts = n.split()
    return parts[0][:3] + "***"


def _get_greeting():
    # Bangladesh Standard Time (UTC+6)
    hour = (datetime.now(timezone.utc).hour + 6) % 24
    if 5 <= hour < 12:
        return "Good Morning"
    elif 12 <= hour < 17:
        return "Good Afternoon"
    elif 17 <= hour < 21:
        return "Good Evening"
    return "Good Night"


@router.get("/", response_class=HTMLResponse)
async def landing_page(request: Request):
    user = await get_current_user_optional(request)
    if user:
        return RedirectResponse(url="/app", status_code=302)
    return templates.TemplateResponse("landing.html", {"request": request})


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    user = await get_current_user_optional(request)
    if user:
        return RedirectResponse(url="/app", status_code=302)
    cfg = _get_settings(get_db())
    return templates.TemplateResponse("auth/login.html", {"request": request, "settings": cfg})


@router.get("/signup", response_class=HTMLResponse)
async def signup_page(request: Request, ref: str = ""):
    user = await get_current_user_optional(request)
    if user:
        return RedirectResponse(url="/app", status_code=302)
    cfg = _get_settings(get_db())
    return templates.TemplateResponse("auth/signup.html", {"request": request, "ref_code": ref, "settings": cfg})


@router.get("/app", response_class=HTMLResponse)
async def dashboard_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    db = get_db()
    cfg = _get_settings(db)

    # Free Mining Plan for Dashboard Balance Card (auto-hide after 3 days expiry)
    now_utc = datetime.now(timezone.utc)
    plans_res = (
        db.table("user_mining_plans")
        .select("*, mining_packages(*)")
        .eq("user_id", user["id"])
        .eq("status", "active")
        .execute()
    )
    free_plan = None
    for p in (plans_res.data or []):
        if p["mining_packages"]["is_free"]:
            exp_str = p.get("expires_at")
            if exp_str:
                exp_dt = datetime.fromisoformat(exp_str.replace("Z", "+00:00"))
                if now_utc >= exp_dt:
                    db.table("user_mining_plans").update({"status": "expired"}).eq("id", p["id"]).execute()
                    continue
            free_plan = p
            break

    return templates.TemplateResponse("app/dashboard.html", {
        "request": request,
        "user": user,
        "settings": cfg,
        "greeting": _get_greeting(),
        "free_plan": free_plan
    })


@router.get("/mining", response_class=HTMLResponse)
async def mining_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    db = get_db()
    now_utc = datetime.now(timezone.utc)
    raw_packages = db.table("mining_packages").select("*").eq("is_active", True).order("sort_order").execute().data or []
    all_user_plans = (
        db.table("user_mining_plans")
        .select("*, mining_packages(*)")
        .eq("user_id", user["id"])
        .execute().data or []
    )
    payment_methods = db.table("payment_methods").select("*").eq("is_active", True).order("sort_order").execute().data or []

    active_by_pkg = {}
    expired_free_pkg_ids = set()
    for p in all_user_plans:
        is_free_pkg = p["mining_packages"]["is_free"]
        exp_str = p.get("expires_at")
        is_expired = (p.get("status") == "expired")
        if exp_str and not is_expired:
            exp_dt = datetime.fromisoformat(exp_str.replace("Z", "+00:00"))
            if now_utc >= exp_dt:
                is_expired = True
                db.table("user_mining_plans").update({"status": "expired"}).eq("id", p["id"]).execute()
        if is_free_pkg and is_expired:
            expired_free_pkg_ids.add(p["package_id"])
        elif not is_expired and p.get("status") == "active":
            active_by_pkg[p["package_id"]] = p

    # Hide free plan completely once its 3-day period expires
    packages = [pkg for pkg in raw_packages if not (pkg["is_free"] and pkg["id"] in expired_free_pkg_ids)]

    return templates.TemplateResponse("app/mining.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "packages": packages,
        "active_by_pkg": active_by_pkg,
        "payment_methods": payment_methods
    })


@router.get("/mining_about", response_class=HTMLResponse)
async def mining_about_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse("app/mining_about.html", {"request": request, "user": user})


@router.get("/refer", response_class=HTMLResponse)
async def refer_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    db = get_db()
    cfg = _get_settings(db)
    claims = db.table("refer_milestone_claims").select("*").eq("user_id", user["id"]).execute().data or []
    claims_map = {c["milestone_target"]: c for c in claims}
    logs = (
        db.table("referral_logs")
        .select("*")
        .eq("referrer_id", user["id"])
        .order("created_at", desc=True)
        .limit(30)
        .execute().data or []
    )
    ref_ids = list({l["referred_user_id"] for l in logs if l.get("referred_user_id")})
    members_map = {}
    if ref_ids:
        m_res = db.table("users").select("id, full_name, avatar_url").in_("id", ref_ids).execute()
        members_map = {m["id"]: m for m in (m_res.data or [])}
    for l in logs:
        m = members_map.get(l.get("referred_user_id")) or {}
        raw_name = m.get("full_name") or "Member"
        l["member_name"] = _mask_display_name(raw_name)
        l["member_avatar"] = m.get("avatar_url") or ""

    return templates.TemplateResponse("app/refer.html", {
        "request": request,
        "user": user,
        "settings": cfg,
        "claims_map": claims_map,
        "logs": logs
    })


@router.get("/tasks", response_class=HTMLResponse)
async def tasks_page(request: Request, submitted: int = 0):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    db = get_db()
    all_tasks = db.table("tasks").select("*").eq("is_active", True).order("created_at", desc=True).execute().data or []
    done_res = (
        db.table("task_submissions")
        .select("task_id")
        .eq("user_id", user["id"])
        .in_("status", ["pending", "approved"])
        .execute().data or []
    )
    hidden_ids = {r["task_id"] for r in done_res}
    available_tasks = [t for t in all_tasks if t["id"] not in hidden_ids]
    return templates.TemplateResponse("app/tasks.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "tasks": available_tasks,
        "submitted": bool(submitted),
    })


@router.get("/task/{task_id}", response_class=HTMLResponse)
async def task_detail_page(request: Request, task_id: int):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    db = get_db()
    t_res = db.table("tasks").select("*").eq("id", task_id).eq("is_active", True).limit(1).execute()
    if not t_res.data:
        return RedirectResponse(url="/tasks", status_code=302)
    done = (
        db.table("task_submissions")
        .select("id")
        .eq("task_id", task_id)
        .eq("user_id", user["id"])
        .in_("status", ["pending", "approved"])
        .limit(1)
        .execute()
    )
    if done.data:
        return RedirectResponse(url="/tasks", status_code=302)
    return templates.TemplateResponse("app/task_detail.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "task": t_res.data[0],
    })


@router.get("/admin/task", response_class=HTMLResponse)
async def admin_task_page(request: Request):
    user = await get_current_user_optional(request)
    if not user or user.get("role") != "admin":
        return RedirectResponse(url="/app", status_code=302)
    db = get_db()
    tasks = db.table("tasks").select("*").order("created_at", desc=True).execute().data or []
    cat_suggestions = {}
    for t in tasks:
        cat = t.get("category")
        if cat and cat not in cat_suggestions:
            cat_suggestions[cat] = {"title": t.get("title", ""), "description": t.get("description", "")}
    pending_subs = (
        db.table("task_submissions")
        .select("*, users(full_name), tasks(title)")
        .eq("status", "pending")
        .order("created_at", desc=True)
        .execute().data or []
    )
    return templates.TemplateResponse("admin/tasks.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "tasks": tasks,
        "cat_suggestions": cat_suggestions,
        "pending_subs": pending_subs,
    })


@router.get("/withdraw", response_class=HTMLResponse)
async def withdraw_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    db = get_db()
    history = (
        db.table("withdrawals")
        .select("*")
        .eq("user_id", user["id"])
        .order("created_at", desc=True)
        .limit(15)
        .execute().data or []
    )
    return templates.TemplateResponse("app/withdraw.html", {"request": request, "user": user, "history": history})


@router.get("/profile", response_class=HTMLResponse)
async def profile_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    db = get_db()
    txs = db.table("transactions").select("*").eq("user_id", user["id"]).order("created_at", desc=True).limit(20).execute().data or []
    return templates.TemplateResponse("app/profile.html", {"request": request, "user": user, "transactions": txs})


@router.get("/video", response_class=HTMLResponse)
async def video_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    cfg = _get_settings(get_db())
    return templates.TemplateResponse("app/video.html", {"request": request, "user": user, "settings": cfg})


@router.get("/update", response_class=HTMLResponse)
async def update_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    updates = get_db().table("app_updates").select("*").eq("is_published", True).order("created_at", desc=True).execute().data or []
    return templates.TemplateResponse("app/update.html", {"request": request, "user": user, "settings": _get_settings(get_db()), "updates": updates})


@router.get("/admin", response_class=HTMLResponse)
async def admin_panel_page(request: Request):
    user = await get_current_user_optional(request)
    if not user or user.get("role") != "admin":
        return RedirectResponse(url="/app", status_code=302)

    from datetime import timedelta
    db = get_db()
    cfg = _get_settings(db)

    # BST (UTC+6) Today & Yesterday ISO boundaries
    now_bst = datetime.now(timezone.utc) + timedelta(hours=6)
    today_start_bst = now_bst.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_start_bst = today_start_bst - timedelta(days=1)

    today_start_utc = (today_start_bst - timedelta(hours=6)).isoformat()
    yesterday_start_utc = (yesterday_start_bst - timedelta(hours=6)).isoformat()

    all_users = db.table("users").select("id, created_at").execute().data or []
    total_users = len(all_users)
    today_users = sum(1 for u in all_users if (u.get("created_at") or "") >= today_start_utc)
    yesterday_users = sum(1 for u in all_users if yesterday_start_utc <= (u.get("created_at") or "") < today_start_utc)

    all_subs = db.table("task_submissions").select("id, status, created_at").execute().data or []
    today_task_subs = sum(1 for s in all_subs if (s.get("created_at") or "") >= today_start_utc)
    yesterday_task_subs = sum(1 for s in all_subs if yesterday_start_utc <= (s.get("created_at") or "") < today_start_utc)
    pending_tasks_count = sum(1 for s in all_subs if s.get("status") == "pending")

    pending_withdrawals = db.table("withdrawals").select("*, users(full_name)").eq("status", "pending").order("created_at", desc=True).execute().data or []
    pending_orders = db.table("mining_orders").select("*, users(full_name, email), mining_packages(name)").eq("status", "pending").order("created_at", desc=True).execute().data or []
    pending_milestones = db.table("refer_milestone_claims").select("*, users!refer_milestone_claims_user_id_fkey(full_name, email, valid_refer_count)").eq("status", "pending").order("created_at", desc=True).execute().data or []
    leadership_apps = db.table("leadership_applications").select("*, users(full_name, email)").eq("status", "pending").order("created_at", desc=True).execute().data or []

    stats = {
        "total_users": total_users,
        "today_users": today_users,
        "yesterday_users": yesterday_users,
        "today_task_subs": today_task_subs,
        "yesterday_task_subs": yesterday_task_subs,
        "pending_tasks_count": pending_tasks_count,
        "total_pending": pending_tasks_count + len(pending_withdrawals) + len(pending_orders) + len(pending_milestones) + len(leadership_apps),
    }

    return templates.TemplateResponse("admin/panel.html", {
        "request": request,
        "user": user,
        "settings": cfg,
        "stats": stats,
        "pending_withdrawals": pending_withdrawals,
        "pending_orders": pending_orders,
        "pending_milestones": pending_milestones,
        "leadership_apps": leadership_apps,
    })


@router.get("/admin/settings", response_class=HTMLResponse)
async def admin_settings_page(request: Request):
    user = await get_current_user_optional(request)
    if not user or user.get("role") != "admin":
        return RedirectResponse(url="/app", status_code=302)

    db = get_db()
    return templates.TemplateResponse("admin/settings.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "packages": db.table("mining_packages").select("*").order("sort_order").execute().data or [],
        "payment_methods": db.table("payment_methods").select("*").order("sort_order").execute().data or [],
        "imgbb_keys": db.table("imgbb_keys").select("*").order("usage_count", desc=False).execute().data or [],
        "mystery_boxes": db.table("mystery_boxes").select("*").order("created_at", desc=True).execute().data or [],
    })


@router.get("/income", response_class=HTMLResponse)
async def income_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    cfg = _get_settings(get_db())
    return templates.TemplateResponse("app/income.html", {"request": request, "user": user, "settings": cfg})


@router.get("/history", response_class=HTMLResponse)
async def history_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    db = get_db()
    cfg = _get_settings(db)
    income_txs = (
        db.table("transactions")
        .select("*")
        .eq("user_id", user["id"])
        .eq("direction", "credit")
        .order("created_at", desc=True)
        .limit(100)
        .execute().data or []
    )
    withdrawals = (
        db.table("withdrawals")
        .select("*")
        .eq("user_id", user["id"])
        .order("created_at", desc=True)
        .limit(100)
        .execute().data or []
    )
    return templates.TemplateResponse("app/history.html", {
        "request": request,
        "user": user,
        "settings": cfg,
        "income_txs": income_txs,
        "withdrawals": withdrawals
    })


@router.get("/games", response_class=HTMLResponse)
async def games_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse("app/coming_soon.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(get_db()),
        "page_title": "মিনি গেমস",
        "page_desc": "মজার সব মিনি গেম খেলে পয়েন্ট ও ক্যাশ রিওয়ার্ড জেতার সুবিধা খুব শীঘ্রই চালু হচ্ছে!",
        "icon_id": "icon-games",
        "icon_bg": "bg-violet-600",
    })


@router.get("/drive", response_class=HTMLResponse)
async def drive_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse("app/coming_soon.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(get_db()),
        "page_title": "ড্রাইভ অফার",
        "page_desc": "সকল সিমের সেরা ইন্টারনেট ও মিনিট ড্রাইভ অফার সেল করে কমিশন আয়ের সেকশনটি শীঘ্রই আসছে!",
        "icon_id": "icon-drive",
        "icon_bg": "bg-teal-600",
    })


@router.get("/mystery", response_class=HTMLResponse)
async def mystery_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    db = get_db()
    boxes = db.table("mystery_boxes").select("max_winners, claimed_count").eq("is_active", True).execute().data or []
    active_gold_remaining = sum(max(0, int(b["max_winners"]) - int(b["claimed_count"])) for b in boxes)
    my_claims = (
        db.table("mystery_claims")
        .select("*, mystery_boxes(title)")
        .eq("user_id", user["id"])
        .order("claimed_at", desc=True)
        .limit(15)
        .execute().data or []
    )
    return templates.TemplateResponse("app/mystery.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "active_gold_remaining": active_gold_remaining,
        "my_claims": my_claims,
    })


@router.get("/spin", response_class=HTMLResponse)
async def spin_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    from datetime import timedelta
    db = get_db()
    today_bst = (datetime.now(timezone.utc) + timedelta(hours=6)).date().isoformat()
    today_rows = (
        db.table("spin_logs")
        .select("id")
        .eq("user_id", user["id"])
        .eq("spin_date", today_bst)
        .execute().data or []
    )
    spins_left = max(0, 2 - len(today_rows))
    history = (
        db.table("spin_logs")
        .select("*")
        .eq("user_id", user["id"])
        .order("created_at", desc=True)
        .limit(15)
        .execute().data or []
    )
    return templates.TemplateResponse("app/spin.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "spins_left": spins_left,
        "history": history,
    })


@router.get("/agent", response_class=HTMLResponse)
async def agent_leadership_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    db = get_db()
    app_res = (
        db.table("leadership_applications")
        .select("*")
        .eq("user_id", user["id"])
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    my_app = app_res.data[0] if app_res.data else None
    return templates.TemplateResponse("app/agent.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "my_application": my_app,
    })



@router.get("/admin/submiton", response_class=HTMLResponse)
async def admin_submissions_page(request: Request):
    user = await get_current_user_optional(request)
    if not user or user.get("role") != "admin":
        return RedirectResponse(url="/app", status_code=302)
    db = get_db()
    pending_subs = (
        db.table("task_submissions")
        .select("*, users(full_name), tasks(title)")
        .eq("status", "pending")
        .order("created_at", desc=True)
        .execute().data or []
    )
    return templates.TemplateResponse("admin/submissions.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "pending_subs": pending_subs,
    })


@router.get("/admin/withdraw", response_class=HTMLResponse)
async def admin_withdraw_page(request: Request):
    user = await get_current_user_optional(request)
    if not user or user.get("role") != "admin":
        return RedirectResponse(url="/app", status_code=302)
    db = get_db()
    pending_withdrawals = (
        db.table("withdrawals")
        .select("*, users(full_name)")
        .eq("status", "pending")
        .order("created_at", desc=True)
        .execute().data or []
    )
    # Count how many times each user was previously rejected
    rej_rows = db.table("withdrawals").select("user_id").eq("status", "rejected").execute().data or []
    reject_counts = {}
    for r in rej_rows:
        uid = r["user_id"]
        reject_counts[uid] = reject_counts.get(uid, 0) + 1

    return templates.TemplateResponse("admin/withdrawals.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "pending_withdrawals": pending_withdrawals,
        "reject_counts": reject_counts,
    })


@router.get("/fb", response_class=HTMLResponse)
async def fb_sell_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    db = get_db()
    cfg = _get_settings(db)
    fb_rate = float(cfg.get("fb_sell_rate", 30.0))
    history = (
        db.table("fb_submissions")
        .select("*")
        .eq("user_id", user["id"])
        .order("created_at", desc=True)
        .limit(30)
        .execute().data or []
    )
    return templates.TemplateResponse("app/fb_sell.html", {
        "request": request,
        "user": user,
        "settings": cfg,
        "fb_rate": fb_rate,
        "history": history,
    })


@router.get("/admin/fb", response_class=HTMLResponse)
async def admin_fb_page(request: Request):
    user = await get_current_user_optional(request)
    if not user or user.get("role") != "admin":
        return RedirectResponse(url="/app", status_code=302)
    db = get_db()
    cfg = _get_settings(db)
    fb_rate = float(cfg.get("fb_sell_rate", 30.0))
    pending_fb = (
        db.table("fb_submissions")
        .select("*, users(full_name)")
        .eq("status", "pending")
        .order("created_at", desc=True)
        .execute().data or []
    )
    return templates.TemplateResponse("admin/fb.html", {
        "request": request,
        "user": user,
        "settings": cfg,
        "fb_rate": fb_rate,
        "pending_fb": pending_fb,
    })


@router.get("/gmail", response_class=HTMLResponse)
async def gmail_page(request: Request):
    user = await get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse("app/coming_soon.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(get_db()),
        "page_title": "জিমেইল সেল",
        "page_desc": "জিমেইল সেল সার্ভিসটি সাময়িক বন্ধ আছে, 3 জানুয়ারি থেকে পুনরায় চালু হবে।",
        "icon_id": "icon-gmail",
        "icon_bg": "bg-rose-500",
    })


@router.get("/admin/user", response_class=HTMLResponse)
async def admin_users_page(request: Request, q: str = "", page: int = 1):
    user = await get_current_user_optional(request)
    if not user or user.get("role") != "admin":
        return RedirectResponse(url="/app", status_code=302)

    import math
    db = get_db()
    per_page = 50
    page = max(1, page)
    offset = (page - 1) * per_page
    search = q.strip()

    query = db.table("users").select("id, full_name, email, role, balance, refer_code, valid_refer_count, avatar_url, is_active, created_at", count="exact")
    if search:
        safe_q = search.replace(",", " ")
        query = query.or_(f"full_name.ilike.%{safe_q}%,email.ilike.%{safe_q}%,refer_code.ilike.%{safe_q}%")

    res = query.order("created_at", desc=True).range(offset, offset + per_page - 1).execute()
    users_list = res.data or []
    total_count = res.count if res.count is not None else len(users_list)
    total_pages = max(1, math.ceil(total_count / per_page))

    return templates.TemplateResponse("admin/users.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "users": users_list,
        "q": search,
        "page": page,
        "total_count": total_count,
        "total_pages": total_pages,
    })


@router.get("/admin/leader", response_class=HTMLResponse)
async def admin_leader_page(request: Request, status: str = "pending"):
    user = await get_current_user_optional(request)
    if not user or user.get("role") != "admin":
        return RedirectResponse(url="/app", status_code=302)

    db = get_db()
    cur_status = status if status in ("pending", "approved", "rejected", "all") else "pending"
    q = db.table("leadership_applications").select("*, users(full_name, email, avatar_url)")
    if cur_status != "all":
        q = q.eq("status", cur_status)
    apps = q.order("created_at", desc=True).limit(100).execute().data or []

    pending_rows = db.table("leadership_applications").select("id").eq("status", "pending").execute().data or []
    return templates.TemplateResponse("admin/leaders.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "apps": apps,
        "cur_status": cur_status,
        "pending_count": len(pending_rows),
    })


@router.get("/admin/reffer", response_class=HTMLResponse)
async def admin_refer_page(request: Request):
    user = await get_current_user_optional(request)
    if not user or user.get("role") != "admin":
        return RedirectResponse(url="/app", status_code=302)

    db = get_db()
    milestones = (
        db.table("refer_milestone_claims")
        .select("*, users!refer_milestone_claims_user_id_fkey(full_name, email, valid_refer_count)")
        .eq("status", "pending")
        .order("created_at", desc=True)
        .execute().data or []
    )
    top_referrers = (
        db.table("users")
        .select("id, full_name, email, refer_code, valid_refer_count, avatar_url")
        .gt("valid_refer_count", 0)
        .order("valid_refer_count", desc=True)
        .limit(15)
        .execute().data or []
    )
    logs = (
        db.table("referral_logs")
        .select("*")
        .order("created_at", desc=True)
        .limit(40)
        .execute().data or []
    )
    all_uids = list({l["referrer_id"] for l in logs if l.get("referrer_id")} | {l["referred_user_id"] for l in logs if l.get("referred_user_id")})
    umap = {}
    if all_uids:
        u_rows = db.table("users").select("id, full_name").in_("id", all_uids).execute().data or []
        umap = {u["id"]: u["full_name"] for u in u_rows}
    for l in logs:
        l["referrer_name"] = umap.get(l.get("referrer_id"), "User")
        l["referred_name"] = umap.get(l.get("referred_user_id"), "Member")

    all_log_flags = db.table("referral_logs").select("is_valid").execute().data or []
    stats = {
        "valid_count": sum(1 for r in all_log_flags if r.get("is_valid")),
        "blocked_count": sum(1 for r in all_log_flags if not r.get("is_valid")),
    }
    return templates.TemplateResponse("admin/refer.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "milestones": milestones,
        "top_referrers": top_referrers,
        "logs": logs,
        "stats": stats,
    })


@router.get("/admin/payout", response_class=HTMLResponse)
async def admin_payout_page(request: Request):
    user = await get_current_user_optional(request)
    if not user or user.get("role") != "admin":
        return RedirectResponse(url="/app", status_code=302)
    return templates.TemplateResponse("admin/payout.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(get_db()),
    })


@router.get("/admin/newbia", response_class=HTMLResponse)
@router.get("/admin/newbie", response_class=HTMLResponse)
async def admin_newbie_page(request: Request):
    user = await get_current_user_optional(request)
    if not user or user.get("role") != "admin":
        return RedirectResponse(url="/app", status_code=302)
    db = get_db()
    all_subs = (
        db.table("task_submissions")
        .select("*, users(full_name), tasks(title)")
        .order("created_at", desc=False)
        .execute().data or []
    )
    user_seen = {}
    newbie_subs = []
    for s in all_subs:
        uid = s["user_id"]
        user_seen[uid] = user_seen.get(uid, 0) + 1
        if user_seen[uid] <= 2 and s.get("status") == "pending":
            s["task_rank"] = user_seen[uid]
            newbie_subs.append(s)
    newbie_subs.reverse()  # Show latest at top

    return templates.TemplateResponse("admin/newbie.html", {
        "request": request,
        "user": user,
        "settings": _get_settings(db),
        "newbie_subs": newbie_subs,
    })
