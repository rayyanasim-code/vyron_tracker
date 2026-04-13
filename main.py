import re
import os
import threading
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from urllib.parse import urlparse, urlunparse
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="Social Video Proxy", version="1.0.0")

API_KEY = os.environ["SCRAPECREATORS_API_KEY"]
APP_API_KEY = os.environ["APP_API_KEY"]
REQUEST_LIMIT = int(os.environ.get("REQUEST_LIMIT", 0))

request_count = 0
count_lock = threading.Lock()

# --------------------------------------------------------------------------- #
#  URL normalisation
# --------------------------------------------------------------------------- #

def normalise_instagram(url: str) -> str:
    url = re.sub(r'https?://(www\.|l\.)?instagram\.com', 'https://www.instagram.com', url)
    parsed = urlparse(url)
    path = parsed.path
    path = re.sub(r'^/reels/', '/reel/', path)
    path = re.sub(r'^/stories/', '/story/', path)
    if not path.endswith('/'):
        path += '/'
    return urlunparse(('https', 'www.instagram.com', path, '', '', ''))


def normalise_tiktok(url: str) -> str:
    url = re.sub(r'https?://(www\.)?tiktok\.com', 'https://www.tiktok.com', url)
    parsed = urlparse(url)
    path = re.sub(r'/+', '/', parsed.path)
    return urlunparse(('https', 'www.tiktok.com', path, '', '', ''))

# --------------------------------------------------------------------------- #
#  URL validation / platform detection
# --------------------------------------------------------------------------- #

INSTAGRAM_PATTERNS = [
    re.compile(r'instagram\.com/reel[s]?/([A-Za-z0-9_-]+)'),
    re.compile(r'instagram\.com/p/([A-Za-z0-9_-]+)'),
    re.compile(r'instagram\.com/tv/([A-Za-z0-9_-]+)'),
]

TIKTOK_PATTERNS = [
    re.compile(r'tiktok\.com/@[\w.]+/video/(\d+)'),
    re.compile(r'vm\.tiktok\.com/([A-Za-z0-9]+)'),
    re.compile(r'tiktok\.com/t/([A-Za-z0-9]+)'),
]

def detect_platform(url: str):
    for pat in INSTAGRAM_PATTERNS:
        if pat.search(url):
            return 'instagram'
    for pat in TIKTOK_PATTERNS:
        if pat.search(url):
            return 'tiktok'
    raise HTTPException(
        status_code=422,
        detail=(
            "URL does not look like an Instagram reel/post or TikTok video. "
            "Accepted: instagram.com/reel/<id>, /p/<id>, tiktok.com/@user/video/<id>"
        )
    )

# --------------------------------------------------------------------------- #
#  ScrapeCreators fetch
# --------------------------------------------------------------------------- #

HEADERS = {"x-api-key": API_KEY}
VAGUE_ERROR = "Service temporarily unavailable. Please try again later."

async def fetch_instagram(url: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                "https://api.scrapecreators.com/v1/instagram/post",
                headers=HEADERS,
                params={"url": url}
            )
    except (httpx.TimeoutException, httpx.RequestError):
        raise HTTPException(status_code=503, detail=VAGUE_ERROR)

    if resp.status_code != 200:
        raise HTTPException(status_code=503, detail=VAGUE_ERROR)

    return resp.json(), dict(resp.headers)


async def fetch_tiktok(url: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                "https://api.scrapecreators.com/v2/tiktok/video",
                headers=HEADERS,
                params={"url": url}
            )
    except (httpx.TimeoutException, httpx.RequestError):
        raise HTTPException(status_code=503, detail=VAGUE_ERROR)

    if resp.status_code != 200:
        raise HTTPException(status_code=503, detail=VAGUE_ERROR)

    return resp.json(), dict(resp.headers)

# --------------------------------------------------------------------------- #
#  Response extraction
# --------------------------------------------------------------------------- #

def extract_instagram_stats(data: dict, raw_headers: dict) -> dict:
    media = data.get("data", {}).get("xdt_shortcode_media", {})

    if not media.get("is_video", False):
        raise HTTPException(status_code=422, detail="This Instagram post is not a video or reel.")

    views = media.get("video_play_count") or media.get("video_view_count")
    if views is not None:
        views = int(views)

    return {
        "platform": "instagram",
        "views": views,
    }


def extract_tiktok_stats(data: dict, raw_headers: dict) -> dict:
    detail = data.get("aweme_detail", {})

    content_type = detail.get("content_type", "video")
    if content_type and content_type != "video":
        raise HTTPException(status_code=422, detail=f"This TikTok post is not a video (type: {content_type}).")

    views = detail.get("statistics", {}).get("play_count")
    if views is not None:
        views = int(views)

    return {
        "platform": "tiktok",
        "views": views,
    }

# --------------------------------------------------------------------------- #
#  Endpoints
# --------------------------------------------------------------------------- #

class VideoRequest(BaseModel):
    url: str
    api_key: str


@app.post("/video-stats")
async def video_stats(body: VideoRequest):
    global request_count

    if body.api_key != APP_API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key.")

    with count_lock:
        if request_count >= REQUEST_LIMIT:
            raise HTTPException(status_code=429, detail="Request limit reached.")

    raw_url = body.url.strip()

    if not raw_url.startswith("http"):
        raise HTTPException(status_code=422, detail="URL must start with http:// or https://")

    platform = detect_platform(raw_url)

    if platform == 'instagram':
        clean_url = normalise_instagram(raw_url)
        data, headers = await fetch_instagram(clean_url)
        result = extract_instagram_stats(data, headers)
    else:
        clean_url = normalise_tiktok(raw_url)
        data, headers = await fetch_tiktok(clean_url)
        result = extract_tiktok_stats(data, headers)

    result["normalised_url"] = clean_url

    with count_lock:
        request_count += 1

    result["requests_remaining"] = REQUEST_LIMIT - request_count
    return JSONResponse(content=result)


@app.get("/usage")
async def usage():
    return {
        "used": request_count,
        "limit": REQUEST_LIMIT,
        "remaining": REQUEST_LIMIT - request_count
    }


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def root():
    return {
        "service": "Social Video Proxy",
        "usage": "POST /video-stats  body: {\"url\": \"<url>\", \"api_key\": \"<your key>\"}",
    }