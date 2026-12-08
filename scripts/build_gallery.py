"""Render every example scene and build a static gallery page.

    uv run python scripts/build_gallery.py                  # all scenes, both orientations
    uv run python scripts/build_gallery.py --only Rebase    # quick check of one scene
    uv run python scripts/build_gallery.py --skip-render    # rebuild the HTML only

The result is a self-contained folder (default ``site/``) with ``index.html``,
the videos and a poster image (the last frame) per video.
"""

from __future__ import annotations

import argparse
import html
import importlib
import inspect
import os
import shutil
import subprocess
import sys
import textwrap
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
ORIENTATIONS = ("vertical", "horizontal")
# Same order as the README.
MODULES = ("basics", "merging", "rewriting", "remotes", "stash", "referencing", "workflows", "styles")
QUALITY = {"l": "480p15", "m": "720p30", "h": "1080p60"}


@dataclass
class Example:
    module: str
    name: str
    doc: str
    source: str


def discover() -> dict[str, tuple[str, list[Example]]]:
    """Scene classes per example module, in source order, with the module docstring."""
    sys.path.insert(0, str(EXAMPLES))
    from common import GitScene

    found: dict[str, tuple[str, list[Example]]] = {}
    for mod_name in MODULES:
        mod = importlib.import_module(mod_name)
        scenes = [
            cls
            for _, cls in inspect.getmembers(mod, inspect.isclass)
            if issubclass(cls, GitScene) and cls is not GitScene and cls.__module__ == mod_name
        ]
        scenes.sort(key=lambda c: inspect.getsourcelines(c)[1])
        examples = [
            Example(mod_name, c.__name__, inspect.cleandoc(c.__doc__ or ""), textwrap.dedent(inspect.getsource(c)))
            for c in scenes
        ]
        found[mod_name] = (inspect.cleandoc(mod.__doc__ or mod_name), examples)
    return found


def render(ex: Example, orientation: str, quality: str, media: Path, out: Path) -> str | None:
    """Render one scene, copy the video to ``out`` and extract a poster. Returns an error or None."""
    media_dir = media / orientation / ex.name  # own dir per job: manim's text cache is not safe to share
    env = {**os.environ, "MANIM_GIT_ORIENTATION": orientation}
    cmd = [
        sys.executable, "-m", "manim", "render", f"-q{quality}", "--progress_bar", "none",
        "--media_dir", str(media_dir), str(EXAMPLES / f"{ex.module}.py"), ex.name,
    ]  # fmt: skip
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, cwd=ROOT)
    video = media_dir / "videos" / ex.module / QUALITY[quality] / f"{ex.name}.mp4"
    if proc.returncode != 0 or not video.exists():
        return f"{ex.module}.{ex.name} ({orientation}) failed:\n{proc.stdout[-2000:]}\n{proc.stderr[-4000:]}"
    target = out / "videos" / orientation / f"{ex.name}.mp4"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(video, target)
    poster = target.with_suffix(".jpg")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.1", "-i", str(target), "-frames:v", "1", "-q:v", "4",
         str(poster)],
        check=True,
    )  # fmt: skip
    print(f"rendered {ex.module}.{ex.name} ({orientation})", flush=True)
    return None


def page(groups: dict[str, tuple[str, list[Example]]], version: str) -> str:
    def e(s: str) -> str:
        return html.escape(s, quote=True)

    nav = "\n".join(f'<a href="#{m}">{e(m)}</a>' for m in groups)
    sections = []
    for mod, (doc, examples) in groups.items():
        cards = []
        for ex in examples:
            cmd = f"uv run manim -pql examples/{ex.module}.py {ex.name}"
            cards.append(f"""
      <article class="card" id="{e(ex.name)}">
        <video muted loop playsinline preload="none" data-name="{e(ex.name)}"
               poster="videos/vertical/{e(ex.name)}.jpg">
          <source src="videos/vertical/{e(ex.name)}.mp4" type="video/mp4">
        </video>
        <div class="body">
          <h3><a href="#{e(ex.name)}">{e(ex.name)}</a></h3>
          <p>{e(ex.doc)}</p>
          <details>
            <summary>Source</summary>
            <pre><code>{e(ex.source)}</code></pre>
            <pre class="cmd"><code>{e(cmd)}</code></pre>
          </details>
        </div>
      </article>""")
        sections.append(f"""
    <section id="{e(mod)}">
      <h2>{e(mod)} <small>examples/{e(mod)}.py</small></h2>
      <p class="lead">{e(doc)}</p>
      <div class="grid">{"".join(cards)}
      </div>
    </section>""")
    count = sum(len(x) for _, x in groups.values())
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>manim-git examples</title>
<style>
  :root {{ --fg:#1b1f24; --muted:#59636e; --line:#d8dee4; --bg:#f6f8fa; --accent:#2E247A; }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; font:16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
          color:var(--fg); background:var(--bg); }}
  header {{ background:#fff; border-bottom:1px solid var(--line); }}
  .wrap {{ max-width:1280px; margin:0 auto; padding:0 24px; }}
  header .wrap {{ padding-top:32px; padding-bottom:20px; }}
  h1 {{ margin:0 0 4px; font-size:2rem; }}
  h1 small {{ font-size:.9rem; color:var(--muted); font-weight:400; }}
  header p {{ margin:4px 0 12px; color:var(--muted); max-width:70ch; }}
  pre {{ margin:0; overflow:auto; background:#0d1117; color:#e6edf3; border-radius:6px; padding:12px;
        font:13px/1.45 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
  header pre {{ display:inline-block; }}
  nav {{ position:sticky; top:0; z-index:1; background:#fffe; backdrop-filter:blur(6px);
         border-bottom:1px solid var(--line); }}
  nav .wrap {{ display:flex; gap:16px; align-items:center; flex-wrap:wrap; padding-top:10px; padding-bottom:10px; }}
  nav a {{ color:var(--fg); text-decoration:none; font-weight:500; }}
  nav a:hover {{ color:var(--accent); }}
  .toggle {{ margin-left:auto; display:flex; border:1px solid var(--line); border-radius:6px; overflow:hidden; }}
  .toggle button {{ border:0; background:#fff; padding:4px 12px; font:inherit; cursor:pointer; }}
  .toggle button[aria-pressed=true] {{ background:var(--accent); color:#fff; }}
  section {{ padding:28px 0 8px; scroll-margin-top:52px; }}
  h2 {{ margin:0; font-size:1.5rem; }}
  h2 small {{ font:400 .85rem ui-monospace, monospace; color:var(--muted); margin-left:8px; }}
  .lead {{ color:var(--muted); margin:4px 0 16px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(380px, 1fr)); gap:20px; }}
  .card {{ background:#fff; border:1px solid var(--line); border-radius:8px; overflow:hidden;
           scroll-margin-top:60px; }}
  .card:target {{ outline:2px solid var(--accent); }}
  video {{ display:block; width:100%; aspect-ratio:16/9; background:#fff; border-bottom:1px solid var(--line);
           cursor:pointer; }}
  .body {{ padding:12px 16px 16px; }}
  h3 {{ margin:0 0 4px; font-size:1.05rem; }}
  h3 a {{ color:inherit; text-decoration:none; }}
  .body p {{ margin:0 0 8px; color:var(--muted); white-space:pre-line; }}
  summary {{ cursor:pointer; color:var(--accent); font-weight:500; }}
  details pre {{ margin-top:8px; max-height:420px; }}
  pre.cmd {{ background:#eef1f4; color:var(--fg); }}
  footer {{ color:var(--muted); padding:32px 0; font-size:.9rem; }}
</style>
</head>
<body>
<header><div class="wrap">
  <h1>manim-git <small>v{e(version)} · {count} examples</small></h1>
  <p>Animated git commit graphs for Manim Community. Every video below is rendered from
     <code>examples/</code>. Open “Source” to see the scene.
     Click a video to play or pause it.</p>
  <pre><code>pip install manim-git</code></pre>
  <p><a href="https://github.com/huesken-org/manim-git">GitHub repository</a></p>
</div></header>
<nav><div class="wrap">
  {nav}
  <div class="toggle" role="group" aria-label="Orientation">
    <button type="button" data-o="vertical" aria-pressed="true">Vertical</button>
    <button type="button" data-o="horizontal" aria-pressed="false">Horizontal</button>
  </div>
</div></nav>
<main class="wrap">{"".join(sections)}
</main>
<footer class="wrap">MIT licensed.</footer>
<script>
  const videos = [...document.querySelectorAll("video")];
  // Play videos while they are visible, pause them otherwise.
  const io = new IntersectionObserver(entries => {{
    for (const en of entries) {{
      const v = en.target;
      if (en.isIntersecting && !v.dataset.paused) v.play().catch(() => {{}});
      else v.pause();
    }}
  }}, {{ threshold: 0.5 }});
  videos.forEach(v => {{
    io.observe(v);
    v.addEventListener("click", () => {{
      if (v.paused) {{ delete v.dataset.paused; v.play(); }} else {{ v.dataset.paused = "1"; v.pause(); }}
    }});
  }});
  // Orientation toggle swaps every video's source.
  document.querySelectorAll(".toggle button").forEach(b => b.addEventListener("click", () => {{
    const o = b.dataset.o;
    document.querySelectorAll(".toggle button").forEach(x => x.setAttribute("aria-pressed", x === b));
    videos.forEach(v => {{
      v.poster = `videos/${{o}}/${{v.dataset.name}}.jpg`;
      v.querySelector("source").src = `videos/${{o}}/${{v.dataset.name}}.mp4`;
      v.load();
    }});
  }}));
</script>
</body>
</html>
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "site")
    ap.add_argument("--media", type=Path, default=ROOT / "media" / "gallery")
    ap.add_argument("--quality", choices=QUALITY, default="m")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--only", nargs="*", help="render only these scene names (the page lists all)")
    ap.add_argument("--skip-render", action="store_true")
    args = ap.parse_args()

    groups = discover()
    if not args.skip_render:
        todo = [
            (ex, o)
            for _, exs in groups.values()
            for ex in exs
            if not args.only or ex.name in args.only
            for o in ORIENTATIONS
        ]
        with ThreadPoolExecutor(args.jobs) as pool:
            errors = [err for err in pool.map(lambda t: render(*t, args.quality, args.media, args.out), todo) if err]
        if errors:
            print("\n\n".join(errors), file=sys.stderr)
            return 1

    from manim_git import __version__

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "index.html").write_text(page(groups, __version__), encoding="utf-8")
    (args.out / ".nojekyll").touch()
    print(f"wrote {args.out / 'index.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
