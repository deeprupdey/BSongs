from datetime import datetime
from pathlib import Path
import re
import subprocess
import sys

SONGS_FILE = Path("songs.txt")
OUTPUT_DIR = Path("output_songs")
FAILED_FILE = Path("failed.txt")

PROGRESS_RE = re.compile(
    r"\[download\]\s+(?P<pct>\d+(?:\.\d+)?)%\s+of\s+~?\s*(?P<total>[0-9.]+\s*[KMGTP]?i?B)"
)

def safe_stem(title: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", title).strip()
    return cleaned or "track"

def fmt_size(num_bytes: float) -> str:
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.2f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"

def parse_size_to_bytes(text: str) -> float | None:
    m = re.match(r"^\s*([0-9.]+)\s*([KMGTP]?i?B)\s*$", text, re.IGNORECASE)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).upper()
    factors = {
        "B": 1,
        "KB": 1024, "KIB": 1024,
        "MB": 1024**2, "MIB": 1024**2,
        "GB": 1024**3, "GIB": 1024**3,
    }
    return val * factors.get(unit, 1)

def draw_bar(pct: float, downloaded: str, total_sz: str, width: int = 24) -> None:
    ratio = min(max(pct / 100.0, 0.0), 1.0)
    filled = int(round(ratio * width))
    bar = "#" * filled + "-" * (width - filled)
    line = f"[{bar}] [{downloaded} / {total_sz}] {pct:5.1f}%"
    sys.stdout.write(f"\r{line:<75}")
    sys.stdout.flush()

def download_with_live_bar(title: str, out_template: str) -> tuple[bool, str]:
    cmd = [
        "yt-dlp",
        "--no-playlist",
        "--no-warnings",
        "--newline",
        "--extract-audio",
        "--audio-format", "mp3",
        "--audio-quality", "2",
        "--output", out_template,
        f"ytsearch1:{title}",
    ]

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    last_error = ""
    draw_bar(0.0, "0.00 KB", "0.00 KB")

    assert proc.stdout is not None
    for raw_line in proc.stdout:
        line = raw_line.strip()
        if not line:
            continue

        match = PROGRESS_RE.search(line)
        if match:
            pct = float(match.group("pct"))
            total_bytes = parse_size_to_bytes(match.group("total"))
            if total_bytes is not None:
                dl_bytes = total_bytes * (pct / 100.0)
                draw_bar(pct, fmt_size(dl_bytes), fmt_size(total_bytes))
            else:
                draw_bar(pct, "0.00 KB", match.group("total"))
        elif "ERROR:" in line or line.startswith("WARNING:"):
            last_error = line

    rc = proc.wait()
    if rc == 0:
        draw_bar(100.0, "DONE", "MP3")
        print()
        return True, ""

    print()
    return False, last_error or f"yt-dlp exited with code {rc}"

def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if not SONGS_FILE.exists():
        SONGS_FILE.write_text("# One song name per line\n", encoding="utf-8")
        print(f"Created {SONGS_FILE}. Add song names and run again.")
        return

    raw_lines = [
        line.strip()
        for line in SONGS_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    songs = list(dict.fromkeys(raw_lines))
    total = len(songs)

    failures: list[str] = []
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for idx, title in enumerate(songs, start=1):
        print(f"[{idx}/{total}] {title}")
        stem = safe_stem(title)
        expected_mp3 = OUTPUT_DIR / f"{stem}.mp3"

        if expected_mp3.exists() and expected_mp3.stat().st_size > 0:
            size_str = fmt_size(expected_mp3.stat().st_size)
            print(f"[########################] [{size_str} / {size_str}] SKIPPED")
            continue

        out_template = str(OUTPUT_DIR / f"{stem}.%(ext)s")
        ok, reason = download_with_live_bar(title, out_template)

        if ok and expected_mp3.exists() and expected_mp3.stat().st_size > 0:
            size_str = fmt_size(expected_mp3.stat().st_size)
            print(f"Saved: {expected_mp3.name} ({size_str})")
        else:
            err = reason or "Missing output MP3"
            print(f"Failed: {err}")
            failures.append(f"{title} | {err} | {stamp}")

    FAILED_FILE.write_text("\n".join(failures) + ("\n" if failures else ""), encoding="utf-8")
    print(f"\nFinished. Failures written to {FAILED_FILE}: {len(failures)}")

if __name__ == "__main__":
    main()