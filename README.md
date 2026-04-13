# Social Video Proxy

FastAPI service that accepts Instagram or TikTok URLs and returns **play count** + **remaining API quota**.

---

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Service info |
| `GET` | `/health` | Health check |
| `POST` | `/video-stats` | Main endpoint |

### POST `/video-stats`

**Request body (JSON):**
```json
{ "url": "https://www.instagram.com/reel/ABC123/" }
```

**Response:**
```json
{
  "platform": "instagram",
  "play_count": 482910,
  "requests_remaining": 48,
  "normalised_url": "https://www.instagram.com/reel/ABC123/"
}
```

---

## Supported URL formats

**Instagram**
- `https://www.instagram.com/reel/<id>/`
- `https://www.instagram.com/reels/<id>/`  ← auto-fixed to `/reel/`
- `https://www.instagram.com/p/<id>/`
- `https://www.instagram.com/tv/<id>/`

**TikTok**
- `https://www.tiktok.com/@user/video/<id>`
- `https://vm.tiktok.com/<short_id>`
- `https://www.tiktok.com/t/<short_id>`

---

## Deploy to Railway

### 1. Push to GitHub
```bash
git init
git add .
git commit -m "initial commit"
gh repo create social-video-proxy --public --push
```

### 2. Create Railway project
1. Go to [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub repo**
2. Select your repo

### 3. Set environment variable
In Railway dashboard → your service → **Variables** tab:

| Key | Value |
|-----|-------|
| `SCRAPECREATORS_API_KEY` | `your_full_api_key_here` |

Railway auto-sets `$PORT` — the `Procfile` already uses it.

### 4. Deploy
Railway auto-deploys on every push to `main`. Done.

---

## Local development

```bash
pip install -r requirements.txt

# set your key
export SCRAPECREATORS_API_KEY=your_key_here

uvicorn main:app --reload
```

Test it:
```bash
curl -X POST http://localhost:8000/video-stats \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.instagram.com/reel/ABC123/"}'
```
