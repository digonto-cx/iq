from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings

# Router imports (পরের ধাপে এই ফাইলগুলো তৈরি হবে)
# from app.routers import pages, auth, dashboard, mining, refer, tasks_earn, admin

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/api/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url=None
)


# Browser থেকে Real Device Model পাওয়ার জন্য Client Hints Middleware
class ClientHintsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["Accept-CH"] = "Sec-CH-UA-Model, Sec-CH-UA-Platform, Sec-CH-UA-Platform-Version"
        response.headers["Permissions-Policy"] = "ch-ua-model=(self), ch-ua-platform-version=(self)"
        return response


app.add_middleware(ClientHintsMiddleware)

# Static & Templates
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


@app.get("/health")
async def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "port": settings.APP_PORT}


# Routers mount (পরের ধাপে uncomment করবেন)
# app.include_router(pages.router)
# app.include_router(auth.router, prefix="/api/auth", tags=["Auth"])
# app.include_router(dashboard.router, prefix="/api/dashboard", tags=["Dashboard"])
# app.include_router(mining.router, prefix="/api/mining", tags=["Mining"])
# app.include_router(refer.router, prefix="/api/refer", tags=["Refer"])
# app.include_router(tasks_earn.router, prefix="/api/earn", tags=["Earn"])
# app.include_router(admin.router, prefix="/api/admin", tags=["Admin"])
