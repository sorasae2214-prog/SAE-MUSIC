import os
import sqlite3
from datetime import date
from pathlib import Path
from typing import Literal
from urllib.parse import quote

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

APP_NAME = "SAE MUSIC API"
DB_PATH = Path(os.getenv("DATABASE_PATH", "/tmp/sae_music.db"))
DAILY_FREE_LIMIT = 5
FAL_MODEL = "mureka/v9/generate/song"
FAL_QUEUE = f"https://queue.fal.run/{FAL_MODEL}"
app = FastAPI(title=APP_NAME, version="1.1.0")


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
    output_format: Literal["mp3", "wav", "flac"] = "mp3"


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


@app.get("/")
def root():
    return {"ok": True, "service": APP_NAME, "version": "1.1.0"}


@app.get("/health")
def health():
    return {"ok": True, "service": APP_NAME, "song_engine": bool(os.getenv("FAL_KEY"))}


@app.get("/api/v1/quota")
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
async def submit_full_song(req: SongRequest, x_client_id: str | None = Header(default=None)):
    client_id = require_client_id(x_client_id)
    fal_key = os.getenv("FAL_KEY")
    if not fal_key:
        raise HTTPException(status_code=503, detail="موتور ساخت آهنگ هنوز پیکربندی نشده است؛ FAL_KEY را در Render تنظیم کنید.")
    if req.mode == "lyrics":
        if not req.lyrics or len(req.lyrics.strip()) < 10:
            raise HTTPException(status_code=422, detail="متن ترانه را وارد کنید.")
        payload = {"lyrics": req.lyrics, "prompt": req.style,
                   "gender": "male" if req.singer == "مرد" else "female",
                   "num_outputs": 1, "output_format": req.output_format}
    else:
        if not req.prompt or len(req.prompt.strip()) < 5:
            raise HTTPException(status_code=422, detail="توضیح آهنگ را وارد کنید.")
        payload = {"prompt": req.prompt, "num_outputs": 1, "output_format": req.output_format}
    remaining = reserve_quota(client_id)
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(FAL_QUEUE, headers={"Authorization": f"Key {fal_key}",
                "Content-Type": "application/json"}, json=payload)
            response.raise_for_status()
            data = response.json()
            request_id = data.get("request_id")
            if not request_id:
                raise ValueError("Provider did not return request_id")
        with db() as conn:
            conn.execute("INSERT INTO song_jobs(request_id, client_id, created_day) VALUES (?, ?, ?)",
                         (request_id, client_id, date.today().isoformat()))
        return {"request_id": request_id, "status": "IN_QUEUE", "remaining": remaining}
    except (httpx.HTTPError, ValueError, KeyError):
        refund_quota(client_id)
        raise HTTPException(status_code=502, detail="ارسال درخواست ساخت آهنگ به سرویس موسیقی ناموفق بود.")


async def owned_job(request_id: str, client_id: str):
    with db() as conn:
        row = conn.execute("SELECT request_id FROM song_jobs WHERE request_id=? AND client_id=?",
                           (request_id, client_id)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="درخواست آهنگ پیدا نشد.")
    return request_id


@app.get("/api/v1/songs/{request_id}/status")
async def song_status(request_id: str, x_client_id: str | None = Header(default=None)):
    client_id = require_client_id(x_client_id)
    await owned_job(request_id, client_id)
    fal_key = os.getenv("FAL_KEY")
    if not fal_key:
        raise HTTPException(status_code=503, detail="موتور موسیقی پیکربندی نشده است.")
    url = f"{FAL_QUEUE}/requests/{quote(request_id, safe='')}/status"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(url, headers={"Authorization": f"Key {fal_key}"})
            response.raise_for_status()
            return response.json()
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="دریافت وضعیت ساخت آهنگ ناموفق بود.")


@app.get("/api/v1/songs/{request_id}/result")
async def song_result(request_id: str, x_client_id: str | None = Header(default=None)):
    client_id = require_client_id(x_client_id)
    await owned_job(request_id, client_id)
    fal_key = os.getenv("FAL_KEY")
    if not fal_key:
        raise HTTPException(status_code=503, detail="موتور موسیقی پیکربندی نشده است.")
    url = f"{FAL_QUEUE}/requests/{quote(request_id, safe='')}"
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.get(url, headers={"Authorization": f"Key {fal_key}"})
            response.raise_for_status()
            return response.json()
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="دریافت فایل آهنگ ناموفق بود.")
