# YouTube Data API OAuth setup

You need this before real uploads (`DRY_RUN=false`).

## Steps

1. Go to https://console.cloud.google.com/
2. Create (or select) a project, e.g. `speed-clipper`
3. **APIs & Services → Library**
   - Enable **YouTube Data API v3**
   - Enable **YouTube Analytics API** (for weekly learning / watch-time later)
4. **APIs & Services → OAuth consent screen**
   - User type: **External**
   - App name: Speed Clipper
   - Add your Gmail as a **Test user**
   - Scopes later requested by the app:
     - `youtube.upload`
     - `youtube.readonly`
     - `yt-analytics.readonly`
5. **Credentials → Create credentials → OAuth client ID**
   - Application type: **Desktop app**
   - Download the JSON
6. Save it as:

```
D:\speed-clipper\credentials\client_secret.json
```

7. First non-dry upload:

```powershell
cd D:\speed-clipper
.\.venv\Scripts\Activate.ps1
$env:DRY_RUN="false"
python run_pipeline.py --stages upload --no-dry-run
```

A browser window opens; sign in with the YouTube channel account that will own the Shorts. Token is saved to `credentials/youtube_token.json`.

## YouTube Studio (Chrome UI uploads)

For Studio-driven uploads (`scripts/watch_studio_upload.py`), open Chrome with the **areeb zs** profile folder **`Profile 4`**:

```powershell
powershell -File scripts\open_youtube_studio.ps1
```

That runs `chrome.exe --profile-directory="Profile 4" https://studio.youtube.com`.

## Quota

Default daily quota is ~10,000 units. A video upload costs ~1,600 units (~6 uploads/day). The uploader stops when the local quota tracker would exceed the limit and retries with backoff on transient errors.
