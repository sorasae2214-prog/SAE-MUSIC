import json
import os
import sqlite3
from datetime import date
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urljoin

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

APP_NAME = "SAE MUSIC API"
APP_VERSION = "2.0.0"
DB_PATH = Path(os.getenv("DATABASE_PATH", "/tmp/sae_music.db"))
DAILY_FREE_LIMIT = 5
ACE_STEP_URL = os.getenv("ACE_STEP_URL", "").strip().rstrip("/")
ACE_STEP_API_KEY = os.getenv("ACE_STEP_API_KEY", "").strip()
app = FastAPI(title=APP_NAME, version=APP_VERSION)


class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=3000)
    style: str = Field(default="پاپ احساسی", max_length=80)
    language: Literal["فارسی", "English", "دو زبانه"] = "فارسی"
    singer: Literal["مرد", "زن"] = "مرد"


class GenerateResponse(BaseModel):
    lyrics: str
    remaining: int
    provider: str


class SongRequest(BaseModel):
    mode: Literal["lyrics", "prompt"] = "lyrics"
    lyrics: str | None = Field(default=None, max_length=5000)
    prompt: str | None = Field(default=None, max_length=1024)
    style: str = Field(default="Persian emotional pop", max_length=200)
    singer: Literal["مرد", "زن"] = "مرد"
    output_format: Literal["mp3", "wav", "flac", "opus", "aac", "wav32"] = "mp3"
    duration: int = Field(default=120, ge=10, le=600)


def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.execute("""CREATE TABLE IF NOT EXISTS usage (
        client_id TEXT NOT NULL, day TEXT NOT NULL, count INTEGER NOT NULL,
        PRIMARY KEY(client_id, day))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS song_jobs (
        request_id TEXT PRIMARY KEY, client_id TEXT NOT NULL, created_day TEXT NOT NULL)""")
    return conn


def require_client_id(value: str | None) -> str:
    if not value or len(value) < 12 or len(value) > 128:
        raise HTTPException(status_code=400, detail="شناسه نصب برنامه معتبر نیست؛ برنامه را به‌روز کنید.")
    return value


def reserve_quota(client_id: str) -> int:
    today = date.today().isoformat()
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO usage(client_id, day, count) VALUES (?, ?, 0)", (client_id, today))
        row = conn.execute("SELECT count FROM usage WHERE client_id=? AND day=?", (client_id, today)).fetchone()
        if row[0] >= DAILY_FREE_LIMIT:
            raise HTTPException(status_code=429, detail="سهمیه رایگان امروز تمام شده است؛ فردا دوباره تلاش کنید.")
        conn.execute("UPDATE usage SET count=count+1 WHERE client_id=? AND day=?", (client_id, today))
        return DAILY_FREE_LIMIT - row[0] - 1


def refund_quota(client_id: str):
    with db() as conn:
        conn.execute("UPDATE usage SET count=MAX(count-1,0) WHERE client_id=? AND day=?",
                     (client_id, date.today().isoformat()))


def ace_headers() -> dict:
    headers = {"Content-Type": "application/json"}
    if ACE_STEP_API_KEY:
        headers["Authorization"] = f"Bearer {ACE_STEP_API_KEY}"
    return headers


def unwrap(payload: dict):
    if payload.get("error"):
        raise HTTPException(status_code=502, detail=f"ACE-Step: {payload['error']}")
    return payload.get("data", payload)


@app.get("/")
def root():
    return {"ok": True, "service": APP_NAME, "version": APP_VERSION}


@app.get("/health")
async def health():
    configured = bool(ACE_STEP_URL)
    result = {"ok": True, "service": APP_NAME, "version": APP_VERSION,
              "song_engine": configured, "engine": "ACE-Step" if configured else None,
              "ace_step_url_configured": configured, "gpu": "unknown"}
    if not configured:
        result["engine_status"] = "not_configured"
        return result
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.get(urljoin(ACE_STEP_URL + "/", "health"), headers=ace_headers())
            response.raise_for_status()
            data = response.json()
        result["engine_status"] = "online"
        result["ace_step_health"] = data
        result["ok"] = True
    except (httpx.HTTPError, ValueError):
        result["engine_status"] = "unreachable"
        result["ok"] = False
    return result


@app.get("/api/v1/quota")
@app.get("/v1/usage")
def quota(x_client_id: str | None = Header(default=None)):
    client_id = require_client_id(x_client_id)
    today = date.today().isoformat()
    with db() as conn:
        row = conn.execute("SELECT count FROM usage WHERE client_id=? AND day=?", (client_id, today)).fetchone()
    used = row[0] if row else 0
    return {"daily_limit": DAILY_FREE_LIMIT, "used": used, "remaining": max(0, DAILY_FREE_LIMIT-used)}


@app.post("/api/v1/songwriting/generate", response_model=GenerateResponse)
async def generate_song(req: GenerateRequest, x_client_id: str | None = Header(default=None)):
    client_id = require_client_id(x_client_id)
    remaining = reserve_quota(client_id)
    gemini_key = os.getenv("GEMINI_API_KEY")
    openrouter_key = os.getenv("OPENROUTER_API_KEY")
    if not gemini_key and not openrouter_key:
        refund_quota(client_id)
        raise HTTPException(status_code=503, detail="موتور ترانه‌سازی روی سرور پیکربندی نشده است.")
    system = ("تو ترانه‌سرای حرفه‌ای موسیقی ایرانی هستی. متن تازه، خوش‌وزن، طبیعی و قابل اجرا بنویس. "
              "ساختار: عنوان، ورس اول، پیش‌کورس، ترجیع‌بند، ورس دوم، بریج و ترجیع‌بند پایانی. "
              "از کلیشه و تکرار بی‌دلیل پرهیز کن. فقط متن ترانه و عنوان را برگردان.")
    user = f"ایده: {req.prompt}\nسبک: {req.style}\nزبان: {req.language}\nجنسیت صدای پیشنهادی: {req.singer}"
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            if gemini_key:
                url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
                response = await client.post(url, params={"key": gemini_key},
                    json={"system_instruction":{"parts":[{"text":system}]},
                          "contents":[{"parts":[{"text":user}]}],
                          "generationConfig":{"temperature":0.85,"maxOutputTokens":1800}})
                response.raise_for_status()
                lyrics = response.json()["candidates"][0]["content"]["parts"][0]["text"]
                provider = "Gemini"
            else:
                response = await client.post("https://openrouter.ai/api/v1/chat/completions",
                    headers={"Authorization":f"Bearer {openrouter_key}","Content-Type":"application/json"},
                    json={"model":os.getenv("OPENROUTER_MODEL","google/gemini-2.0-flash-001"),
                          "messages":[{"role":"system","content":system},{"role":"user","content":user}],
                          "temperature":0.85,"max_tokens":1800})
                response.raise_for_status()
                lyrics = response.json()["choices"][0]["message"]["content"]
                provider = "OpenRouter"
        return GenerateResponse(lyrics=lyrics, remaining=remaining, provider=provider)
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        refund_quota(client_id)
        raise HTTPException(status_code=502, detail="ارتباط با موتور ترانه‌سازی ناموفق بود؛ دوباره تلاش کنید.")


@app.post("/api/v1/songs")
@app.post("/v1/music/start")
async def submit_full_song(req: SongRequest, x_client_id: str | None = Header(default=None)):
    client_id = require_client_id(x_client_id)
    if not ACE_STEP_URL:
        raise HTTPException(status_code=503, detail="سرور ACE-Step متصل نیست. ACE_STEP_URL را در Render تنظیم کنید.")
    if req.mode == "lyrics":
        if not req.lyrics or len(req.lyrics.strip()) < 10:
            raise HTTPException(status_code=422, detail="متن ترانه را وارد کنید.")
        lyrics = req.lyrics.strip()
    else:
        if not req.prompt or len(req.prompt.strip()) < 5:
            raise HTTPException(status_code=422, detail="توضیح آهنگ را وارد کنید.")
        lyrics = ""
    payload = {
        "prompt": (req.style + (", male lead vocal" if req.singer == "مرد" else ", female lead vocal")) if req.mode == "lyrics" else req.prompt,
        "lyrics": lyrics,
        "thinking": True,
        "use_format": False,
        "vocal_language": "fa" if req.mode == "lyrics" else "auto",
        "audio_format": req.output_format,
        "audio_duration": req.duration,
        "batch_size": 1,
        "inference_steps": 8,
        "task_type": "text2music"
    }
    remaining = reserve_quota(client_id)
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(urljoin(ACE_STEP_URL + "/", "release_task"),
                                         headers=ace_headers(), json=payload)
            response.raise_for_status()
            data = unwrap(response.json())
            request_id = data.get("task_id") or data.get("request_id")
            if not request_id:
                raise ValueError("ACE-Step did not return task_id")
        with db() as conn:
            conn.execute("INSERT INTO song_jobs(request_id, client_id, created_day) VALUES (?, ?, ?)",
                         (request_id, client_id, date.today().isoformat()))
        return {"request_id": request_id, "task_id": request_id, "status": data.get("status", "queued"),
                "queue_position": data.get("queue_position"), "remaining": remaining, "engine": "ACE-Step"}
    except HTTPException:
        refund_quota(client_id)
        raise
    except (httpx.HTTPError, ValueError, KeyError):
        refund_quota(client_id)
        raise HTTPException(status_code=502, detail="ارسال درخواست به ACE-Step ناموفق بود؛ نشانی سرور و سلامت موتور را بررسی کنید.")


async def owned_job(request_id: str, client_id: str):
    with db() as conn:
        row = conn.execute("SELECT request_id FROM song_jobs WHERE request_id=? AND client_id=?",
                           (request_id, client_id)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="درخواست آهنگ پیدا نشد.")
    return request_id


async def query_ace_task(request_id: str):
    if not ACE_STEP_URL:
        raise HTTPException(status_code=503, detail="سرور ACE-Step متصل نیست.")
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(urljoin(ACE_STEP_URL + "/", "query_result"),
                                     headers=ace_headers(), json={"task_id_list": [request_id]})
        response.raise_for_status()
        payload = response.json()
    data = unwrap(payload)
    rows = data if isinstance(data, list) else data.get("data", [])
    if not rows:
        raise HTTPException(status_code=404, detail="وضعیت این کار در ACE-Step پیدا نشد.")
    return rows[0]


@app.get("/api/v1/songs/{request_id}/status")
async def song_status(request_id: str, x_client_id: str | None = Header(default=None)):
    client_id = require_client_id(x_client_id)
    await owned_job(request_id, client_id)
    try:
        task = await query_ace_task(request_id)
        status = task.get("status", 0)
        return {"request_id": request_id, "task_id": request_id,
                "status": "succeeded" if status == 1 else "failed" if status == 2 else "processing",
                "status_code": status, "error": task.get("error")}
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="دریافت وضعیت از ACE-Step ناموفق بود.")


@app.get("/api/v1/songs/{request_id}/result")
async def song_result(request_id: str, x_client_id: str | None = Header(default=None)):
    client_id = require_client_id(x_client_id)
    await owned_job(request_id, client_id)
    try:
        task = await query_ace_task(request_id)
        status = task.get("status", 0)
        if status == 0:
            return {"request_id": request_id, "status": "processing"}
        if status == 2:
            raise HTTPException(status_code=502, detail=task.get("error") or "ساخت آهنگ در ACE-Step ناموفق بود.")
        raw = task.get("result", [])
        result = json.loads(raw) if isinstance(raw, str) else raw
        item = result[0] if isinstance(result, list) and result else result
        if not isinstance(item, dict) or not item.get("file"):
            raise HTTPException(status_code=502, detail="فایل خروجی در پاسخ ACE-Step وجود ندارد.")
        audio_path = item["file"]
        return {"request_id": request_id, "status": "succeeded",
                "audio_url": f"/api/v1/songs/{request_id}/audio",
                "format": item.get("audio_format"), "metadata": item.get("metas", {})}
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="دریافت نتیجه از ACE-Step ناموفق بود.")


@app.get("/api/v1/songs/{request_id}/audio")
async def song_audio(request_id: str, x_client_id: str | None = Header(default=None)):
    client_id = require_client_id(x_client_id)
    await owned_job(request_id, client_id)
    try:
        task = await query_ace_task(request_id)
        if task.get("status") != 1:
            raise HTTPException(status_code=409, detail="فایل آهنگ هنوز آماده نیست.")
        raw = task.get("result", [])
        result = json.loads(raw) if isinstance(raw, str) else raw
        item = result[0] if isinstance(result, list) and result else result
        audio_path = item.get("file") if isinstance(item, dict) else None
        if not audio_path:
            raise HTTPException(status_code=404, detail="مسیر فایل صوتی در پاسخ موتور وجود ندارد.")
        audio_url = audio_path if audio_path.startswith("http") else (urljoin(ACE_STEP_URL + "/", "v1/audio") + "?path=" + quote(audio_path, safe=""))
        async with httpx.AsyncClient(timeout=90) as client:
            upstream = await client.get(audio_url, headers=ace_headers())
            upstream.raise_for_status()
            content = upstream.content
            media_type = upstream.headers.get("content-type", "audio/mpeg")
        return StreamingResponse(iter([content]), media_type=media_type,
                                 headers={"Content-Disposition": 'attachment; filename="sae-music-output"'})
    except HTTPException:
        raise
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="دانلود فایل صوتی از ACE-Step ناموفق بود.")
