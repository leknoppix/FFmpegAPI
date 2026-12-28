"""Main FastAPI application entry point."""

from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from app.core.config import settings
from app.core.security import SecurityHeadersMiddleware
from app.core.auth import get_current_user_dep as get_auth_dependency
from app.api.v2.jobs import router as jobs_router
from app.api.v2.tasks import router as tasks_router
from app.api.v2.audio import router as audio_router
from app.api.v2.uploads import router as uploads_router
from app.web.routes import router as web_router
import os

app = FastAPI(
    title="FFmpeg API",
    description="CloudConvert v2-compatible audio conversion API",
    version="0.1.0",
    docs_url="/docs" if settings.swagger_enabled else None,
    redoc_url="/redoc" if settings.swagger_enabled else None,
)

# Security headers (always)
app.add_middleware(SecurityHeadersMiddleware)

# CORS – limit to trusted origins in production
if settings.web_ui_enabled:
    origins = [settings.app_base_url]
    if "localhost" not in settings.app_base_url and "127.0.0.1" not in settings.app_base_url:
        origins.extend(["http://localhost:8000", "http://127.0.0.1:8000"])
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Include API v2 routes with auth dependency
auth_dep = Depends(get_auth_dependency())
app.include_router(jobs_router, prefix=settings.api_base_path, dependencies=[auth_dep])
app.include_router(tasks_router, prefix=settings.api_base_path, dependencies=[auth_dep])
app.include_router(audio_router, prefix=settings.api_base_path, dependencies=[auth_dep])
app.include_router(uploads_router, prefix=settings.api_base_path, dependencies=[auth_dep])

# Include web routes for account management
app.include_router(web_router)


@app.get("/", include_in_schema=False)
async def root():
    """Root endpoint returning API info."""
    return {
        "name": "FFmpeg API",
        "version": "0.1.0",
        "compatibility": "CloudConvert v2",
        "docs": settings.api_base_path.rstrip("/"),
    }


@app.get("/health", include_in_schema=False)
async def health():
    """Health check endpoint returning system resources as JSON."""
    # Read /proc files for system info
    def read_file(path):
        try:
            with open(path) as f:
                return f.read().strip()
        except Exception:
            return None

    # Memory info from /proc/meminfo
    meminfo = {}
    content = read_file("/proc/meminfo")
    if content:
        for line in content.split("\n"):
            parts = line.split(":")
            if len(parts) == 2:
                key = parts[0].strip()
                val = parts[1].strip().split()[0]
                meminfo[key] = int(val)

    mem_total = meminfo.get("MemTotal", 0) // 1024
    mem_available = meminfo.get("MemAvailable", 0) // 1024
    mem_used = mem_total - mem_available

    # CPU load from /proc/loadavg
    loadavg = read_file("/proc/loadavg")
    load = loadavg.split()[:3] if loadavg else ["N/A", "N/A", "N/A"]

    # Disk info
    stat = os.statvfs("/data")
    disk_total = (stat.f_blocks * stat.f_frsize) // (1024 * 1024 * 1024)
    disk_free = (stat.f_bavail * stat.f_frsize) // (1024 * 1024 * 1024)
    disk_used = disk_total - disk_free

    # Uptime
    uptime_content = read_file("/proc/uptime")
    uptime = float(uptime_content.split()[0]) if uptime_content else 0
    uptime_str = f"{int(uptime // 3600)}h {int((uptime % 3600) // 60)}m"

    # Process count
    proc_count = len([d for d in os.listdir("/proc") if d.isdigit()])

    # Return JSON
    return JSONResponse(content={
        "status": "healthy",
        "uptime": uptime_str,
        "cpu_load_1min": load[0],
        "memory": {
            "total_mb": mem_total,
            "used_mb": mem_used,
            "available_mb": mem_available,
            "usage_percent": round(mem_used / mem_total * 100, 1) if mem_total > 0 else 0,
        },
        "disk": {
            "total_gb": disk_total,
            "used_gb": disk_used,
            "free_gb": disk_free,
            "usage_percent": round(disk_used / disk_total * 100, 1) if disk_total > 0 else 0,
        },
        "processes": proc_count,
    })


@app.get("/health/html", include_in_schema=False)
async def health_html():
    """Health check endpoint returning system resources as HTML."""
    # Read /proc files for system info
    def read_file(path):
        try:
            with open(path) as f:
                return f.read().strip()
        except Exception:
            return None

    # Memory info from /proc/meminfo
    meminfo = {}
    content = read_file("/proc/meminfo")
    if content:
        for line in content.split("\n"):
            parts = line.split(":")
            if len(parts) == 2:
                key = parts[0].strip()
                val = parts[1].strip().split()[0]
                meminfo[key] = int(val)

    mem_total = meminfo.get("MemTotal", 0) // 1024
    mem_available = meminfo.get("MemAvailable", 0) // 1024
    mem_used = mem_total - mem_available

    # CPU load from /proc/loadavg
    loadavg = read_file("/proc/loadavg")
    load = loadavg.split()[:3] if loadavg else ["N/A", "N/A", "N/A"]

    # Disk info
    stat = os.statvfs("/data")
    disk_total = (stat.f_blocks * stat.f_frsize) // (1024 * 1024 * 1024)
    disk_free = (stat.f_bavail * stat.f_frsize) // (1024 * 1024 * 1024)
    disk_used = disk_total - disk_free

    # Uptime
    uptime_content = read_file("/proc/uptime")
    uptime = float(uptime_content.split()[0]) if uptime_content else 0
    uptime_str = f"{int(uptime // 3600)}h {int((uptime % 3600) // 60)}m"

    # Process count
    proc_count = len([d for d in os.listdir("/proc") if d.isdigit()])

    # Calculate percentages
    mem_percent = round(mem_used / mem_total * 100, 1) if mem_total > 0 else 0
    disk_percent = round(disk_used / disk_total * 100, 1) if disk_total > 0 else 0

    # Build HTML using string concatenation to avoid format issues
    html = "<!DOCTYPE html>\n"
    html += "<html lang=\"en\">\n"
    html += "<head>\n"
    html += "    <meta charset=\"UTF-8\">\n"
    html += "    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">\n"
    html += "    <title>FFmpeg API - Health Check</title>\n"
    html += "    <style>\n"
    html += "        body { font-family: Arial, sans-serif; max-width: 800px; margin: 40px auto; line-height: 1.6; color: #333; }\n"
    html += "        h1 { color: #2c3e50; }\n"
    html += "        h2 { color: #3498db; margin-top: 30px; }\n"
    html += "        .card { background: #f8f9fa; border-radius: 8px; padding: 20px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }\n"
    html += "        .metric { margin: 10px 0; }\n"
    html += "        .label { font-weight: bold; color: #555; }\n"
    html += "        .usage { width: 100%; height: 20px; background: #e9ecef; border-radius: 4px; overflow: hidden; margin-top: 5px; }\n"
    html += "        .usage-bar { height: 100%; width: " + str(mem_percent) + "%; background: #e74c3c; transition: width 0.3s; }\n"
    html += "    </style>\n"
    html += "</head>\n"
    html += "<body>\n"
    html += "    <h1>FFmpeg API - Health Check</h1>\n"
    html += "    <div class=\"card\">\n"
    html += "        <h2>Status</h2>\n"
    html += "        <div class=\"metric\"><span class=\"label\">Status</span> <strong>healthy</strong></div>\n"
    html += "        <div class=\"metric\"><span class=\"label\">Uptime</span> <strong>" + uptime_str + "</strong></div>\n"
    html += "        <div class=\"metric\"><span class=\"label\">Processes</span> <strong>" + str(proc_count) + "</strong></div>\n"
    html += "    </div>\n"
    html += "    <div class=\"card\">\n"
    html += "        <h2>CPU Load</h2>\n"
    html += "        <div class=\"metric\"><span class=\"label\">1-min load</span> <strong>" + str(load[0]) + "</strong></div>\n"
    html += "        <div class=\"usage\"><div class=\"usage-bar\"></div></div>\n"
    html += "    </div>\n"
    html += "    <div class=\"card\">\n"
    html += "        <h2>Memory</h2>\n"
    html += "        <div class=\"metric\"><span class=\"label\">Total</span> " + str(mem_total) + " MB</div>\n"
    html += "        <div class=\"metric\"><span class=\"label\">Used</span> " + str(mem_used) + " MB</div>\n"
    html += "        <div class=\"metric\"><span class=\"label\">Available</span> " + str(mem_available) + " MB</div>\n"
    html += "        <div class=\"usage\"><div class=\"usage-bar\" style=\"width: " + str(mem_percent) + "%\"></div></div>\n"
    html += "    </div>\n"
    html += "    <div class=\"card\">\n"
    html += "        <h2>Disk (/data)</h2>\n"
    html += "        <div class=\"metric\"><span class=\"label\">Total</span> " + str(disk_total) + " GB</div>\n"
    html += "        <div class=\"metric\"><span class=\"label\">Used</span> " + str(disk_used) + " GB</div>\n"
    html += "        <div class=\"metric\"><span class=\"label\">Free</span> " + str(disk_free) + " GB</div>\n"
    html += "        <div class=\"usage\"><div class=\"usage-bar\" style=\"width: " + str(disk_percent) + "%\"></div></div>\n"
    html += "    </div>\n"
    html += "</body>\n"
    html += "</html>\n"

    return HTMLResponse(content=html)