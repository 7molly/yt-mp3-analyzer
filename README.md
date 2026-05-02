# yt-mp3-analyzer

Windows desktop app (CustomTkinter) that

1. **Downloads MP3** from a YouTube URL using `yt-dlp` + bundled `ffmpeg`.
2. **Analyzes audio** — musical key, tempo (BPM), and global detune in cents — using `librosa`.

The two features are split into separate tabs.  After a successful download the file path is forwarded to the *Analyze* tab automatically.

## Download a prebuilt `.exe`

Every push to a branch or PR builds a Windows `.exe` via GitHub Actions.

1. Open the [Actions tab](../../actions/workflows/build.yml).
2. Click the latest successful run.
3. Scroll to **Artifacts** → download `yt-mp3-analyzer-windows.zip`.
4. Unzip and run `yt-mp3-analyzer.exe`.  No Python or ffmpeg installation needed — both are bundled.

## Run from source

```bash
python -m pip install -r requirements.txt
python -m app
```

You will need `ffmpeg` available in `PATH` for the download tab to work.

## Build the `.exe` locally (Windows)

```powershell
python -m pip install -r requirements-dev.txt
$env:FFMPEG_BINARY = "C:\path\to\ffmpeg.exe"   # optional, will be bundled if set
pyinstaller --noconfirm --clean build.spec
# → dist\yt-mp3-analyzer.exe
```

## How the analysis works

| Metric  | Algorithm                                                                   |
|---------|-----------------------------------------------------------------------------|
| Key     | CQT chromagram → Krumhansl–Schmuckler key profile correlation (24 keys)     |
| BPM     | `librosa.beat.beat_track` (onset-strength based dynamic-programming tempo)  |
| Detune  | `librosa.estimate_tuning` — fractional-semitone offset of A=440 → cents     |

Detune is reported in **cents** (1 semitone = 100 cents).  Negative = flat, positive = sharp.

## License

MIT — see [LICENSE](LICENSE).
