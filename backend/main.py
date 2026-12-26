import os
import sqlite3
from datetime import date
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

APP_NAME = "SAE MUSIC API"
DB_PATH = Path(os.getenv("DATABASE_PATH", "/tmp/sae_music.db"))
DAILY_FREE_LIMIT = 5
app = FastAPI(title=APP_NAME, version="1.0.0")

class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=3000)
    style: str = Field(default="پاپ احساسی", max_length=80)
    language: Literal["فارسی", "English", "دو زبانه"] = "فارسی"
    singer: Literal["مرد", "زن"] = "مرد"

class GenerateResponse(BaseModel):
    lyrics: str
    remaining: int
    provider: str

def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""CREATE TABLE IF NOT EXISTS usage (
        client_id TEXT NOT NULL, day TEXT NOT NULL, count INTEGER NOT NULL,
        PRIMARY KEY(client_id, day))""")
    return conn

def reserve_quota(client_id: str) -> int:
    today = date.today().isoformat()
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO usage(client_id, day, count) VALUES (?, ?, 0)", (client_id, today))
        row = conn.execute("SELECT count FROM usage WHERE client_id=? AND day=?", (client_id, today)).fetchone()
        if row[0] >= DAILY_FREE_LIMIT:
            raise HTTPException(status_code=429, detail="سهمیه رایگان امروز تمام شده است.")
        conn.execute("UPDATE usage SET count=count+1 WHERE client_id=? AND day=?", (client_id, today))
        return DAILY_FREE_LIMIT - row[0] - 1

@app.get("/")
def root():
    return {"ok": True, "service": APP_NAME, "version": "1.0.0"}

@app.get("/health")
def health():
    return {"ok": True, "service": APP_NAME}

@app.post("/api/v1/songwriting/generate", response_model=GenerateResponse)
async def generate_song(req: GenerateRequest):
    client_id = "anonymous"
    remaining = reserve_quota(client_id)
    gemini_key = os.getenv("GEMINI_API_KEY")
    openrouter_key = os.getenv("OPENROUTER_API_KEY")
    if not gemini_key and not openrouter_key:
        with db() as conn:
            conn.execute("UPDATE usage SET count=MAX(count-1,0) WHERE client_id=? AND day=?",
                         (client_id, date.today().isoformat()))
        raise HTTPException(status_code=503, detail="موتور ترانه‌سازی هنوز روی سرور پیکربندی نشده است.")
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
                data = response.json()
                lyrics = data["candidates"][0]["content"]["parts"][0]["text"]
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
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        with db() as conn:
            conn.execute("UPDATE usage SET count=MAX(count-1,0) WHERE client_id=? AND day=?",
                         (client_id, date.today().isoformat()))
        raise HTTPException(status_code=502, detail="ارتباط با موتور هوش مصنوعی ناموفق بود؛ دوباره تلاش کنید.") from exc
