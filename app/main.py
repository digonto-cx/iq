import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import settings
from app.routers import pages, auth, mining, refer, tasks_earn, admin, upload

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/api/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url=None,
)


# 1. Client Hints Middleware (Browser থেকে আসল ফোনের মডেল পাওয়ার জন্য)
class ClientHintsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["Accept-CH"] = "Sec-CH-UA-Model, Sec-CH-UA-Platform, Sec-CH-UA-Platform-Version"
        response.headers["Permissions-Policy"] = "ch-ua-model=(self), ch-ua-platform-version=(self)"
        return response


app.add_middleware(ClientHintsMiddleware)

# 2. Static Files & Templates
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


# 3. Exception Handlers (API vs HTML Page অনুযায়ী রেসপন্স)
@app.exception_handler(StarletteHTTPException)
async def custom_http_exception_handler(request: Request, exc: StarletteHTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    if exc.status_code == 401:
        return RedirectResponse(url="/login", status_code=302)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


# 4. Health Check (VPS Nginx / Uptime monitoring)
@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "port": settings.APP_PORT,
    }


# 5. Mount All Routers
app.include_router(pages.router)
app.include_router(auth.router, prefix="/api/auth", tags=["Auth"])
app.include_router(mining.router, prefix="/api/mining", tags=["Mining"])
app.include_router(refer.router, prefix="/api/refer", tags=["Refer"])
app.include_router(tasks_earn.router, prefix="/api/earn", tags=["Earn"])
app.include_router(admin.router, prefix="/api/admin", tags=["Admin"])
app.include_router(upload.router, prefix="/api/upload", tags=["Upload"])


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=settings.ENVIRONMENT != "production",
    )
