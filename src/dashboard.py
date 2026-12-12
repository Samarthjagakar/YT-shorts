"""Build the local review page for the upload queue."""
from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4


def write_dashboard(root: Path, rows: list[dict]) -> Path:
    cards = []
    for i, row in enumerate(rows):
        values = {key: escape(str(row.get(key, ""))) for key in (
            "topic", "title", "series_name", "scheduled_at_ist", "title_a", "title_b", "title_c",
            "description", "tags", "pinned_comment")}
        mobile = row["mode"] == "shorts"
        video = quote(row["video_file"])
        poster = quote(row.get("thumbnail_path", ""))
        when = datetime.fromisoformat(row["scheduled_at_ist"])
        slot = f"{when:%Y-%m-%d} · {when.hour % 12 or 12}:{when:%M %p} IST"
        verification = row.get("verification", {})
        duration = verification.get("video_seconds")
        loudness = verification.get("integrated_lufs")
        details = f'<p class="specs">{duration:.2f} s · {loudness:.2f} LUFS</p>' if duration and loudness is not None else ""
        studio = ""
        if video_id := row.get("youtube_video_id"):
            edit = f"https://studio.youtube.com/video/{quote(video_id, safe='')}/edit"
            privacy = escape(row.get("youtube_privacy_status") or "private")
            thumbnail_status = escape(row.get("youtube_thumbnail_status") or "pending")
            studio = (f'<p class="specs"><a href="{edit}">YouTube Studio · {escape(video_id)}</a>'
                      f' · {privacy} · thumbnail {thumbnail_status}</p>')
        opening_review = ""
        if row.get("opening_b_file"):
            alternative = quote(row["opening_b_file"])
            a, b = (quote(row[key]) for key in ("opening_a_frame","opening_b_frame"))
            seconds = escape(str(row["opening_test_seconds"]))
            opening_review = (f'<details class="opening"><summary>Compare openings · first {seconds}s</summary>'
                              f'<div class="opening-grid"><a href="{video}"><img loading="lazy" width="1080" height="1920" '
                              f'src="{a}" alt="Opening A">Play A</a><a href="{alternative}"><img loading="lazy" '
                              f'width="1080" height="1920" src="{b}" alt="Opening B">Play B</a></div></details>')
        copies = []
        for key, label in (("title_a","Title A"),("title_b","Title B"),("title_c","Title C"),
                           ("description","Description"),("tags","Tags"),("pinned_comment","Pinned comment")):
            name = f"copy-{i}-{key}"
            copies.append(f'<div class="copy"><div><strong>{label}</strong><button data-copy="{name}">Copy</button></div>'
                          f'<pre id="{name}">{values[key]}</pre></div>')
        cards.append(f'''
<article>
  <div class="heading"><div><p>{values["series_name"]}</p><h2>{values["title"] or values["topic"]}</h2>{details}{studio}</div>
  <time datetime="{values["scheduled_at_ist"]}">{slot}</time></div>
  <div class="layout"><div><div class="media {'portrait' if mobile else 'landscape'}">
  <video controls preload="none" playsinline poster="{poster}" src="{video}"></video></div>
  <div class="links"><a href="{video}">Open MP4</a> <a href="{poster}">Open thumbnail</a></div>{opening_review}</div>
  <div>{''.join(copies)}</div></div>
</article>''')
    page = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>MetricFlow | Upload Review</title><style>
:root{color-scheme:dark;font-family:Segoe UI,Arial,sans-serif;background:#0b0f19;color:#f0f4fc}
body{max-width:1160px;margin:0 auto;padding:42px 24px}
h1{font-size:clamp(2rem,5vw,3.4rem);margin:0 0 36px} h2{margin:0;line-height:1.25}
article{border:1px solid #2b364b;background:#111827;border-radius:16px;padding:22px;margin:0 0 20px}
.heading{display:flex;justify-content:space-between;align-items:flex-start;gap:20px;margin-bottom:18px}
.heading p{color:#4ee1ae;margin:0 0 5px}.heading time{color:#c4cfdf;white-space:nowrap}
.heading .specs{color:#aebbd0;margin:6px 0 0;font-size:.9rem}
.layout{display:grid;grid-template-columns:minmax(170px,295px) 1fr;gap:22px}
.media{overflow:hidden;border-radius:12px;background:#080b12}
.portrait{aspect-ratio:9/16;max-width:240px}.landscape{aspect-ratio:16/9}
video{display:block;width:100%;height:100%} .links{display:flex;gap:16px;margin:12px 0}
a{color:#89dcca}.copy{background:#0b1220;border:1px solid #263146;border-radius:8px;margin-bottom:9px;padding:10px 12px}
.copy div{display:flex;justify-content:space-between;align-items:center;gap:12px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;color:#cbd5e1;margin:4px 0 0}
button{border:1px solid #3d776b;color:#d4fff0;background:#15352f;border-radius:6px;padding:5px 11px;cursor:pointer}
button:focus-visible,a:focus-visible{outline:2px solid #69e9bd;outline-offset:3px}
.opening{padding:10px;border:1px solid #2b364b;border-radius:8px}.opening summary{cursor:pointer}
.opening-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px}.opening-grid img{display:block;width:100%;height:auto;border-radius:6px}
@media(max-width:700px){.layout{grid-template-columns:1fr}.heading{display:block}time{display:block;margin-top:6px}}
</style><main><h1>MetricFlow Upload Review</h1>""" + "".join(cards) + """</main>
<script>
document.addEventListener('click', async (event) => {
  const button = event.target.closest('button[data-copy]');
  if (!button) return;
  const node = document.getElementById(button.dataset.copy);
  try {
    if (!navigator.clipboard) throw new Error();
    await navigator.clipboard.writeText(node.textContent);
  } catch (_) {
    const selection = getSelection();
    const range = document.createRange();
    range.selectNodeContents(node);
    selection.removeAllRanges();
    selection.addRange(range);
    const ok = document.execCommand('copy');
    if (ok) selection.removeAllRanges();
    else { button.textContent = 'Press Ctrl+C'; return; }
  }
  button.textContent = 'Copied';
  setTimeout(() => { button.textContent = 'Copy'; }, 1000);
});
</script></html>"""
    destination = root / "dashboard.html"
    stage = root / f".dashboard-{uuid4().hex}.tmp"
    try:
        stage.write_text(page, encoding="utf-8")
        stage.replace(destination)
    finally:
        stage.unlink(missing_ok=True)
    return destination
