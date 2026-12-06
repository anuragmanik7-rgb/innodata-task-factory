"""Turn the raw terminal recording into the walkthrough video.

    python demo-video/tools/assemble_demo.py [raw.mp4]

Inputs : demo-video/raw/demo-*.mp4 (newest) and demo-video/raw/markers.csv written by run-demo.ps1.
Output : demo-video/final/tfactory-walkthrough.mp4 and tfactory-walkthrough.srt

What it does: long commands (prepare, build, harbor nop/oracle) are played at the speed in the markers (a time-lapse, nothing is
cut), everything else at normal speed; the frame is padded to 1280x720; each step gets a caption bar with the narration sentence.
"""
from __future__ import annotations

import csv
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "raw"
FINAL = ROOT / "final"

CAPTIONS = {
    1: "A pipeline, not hand-written tasks: it reads pallets/click 8.5.1 and builds five Harbor feature tasks, checked by the organizers' own commands.",
    2: "prepare: the commit is pinned to its 40-character hash and the existing suite runs three times in Docker; flaky tests are dropped. (Time-lapse.)",
    3: "mine: one model call lists feature areas and proposes candidates; any whose new names already exist upstream are dropped.",
    4: "select: structural rules, then two model checks (behaviour-level novelty, pairwise mechanic); every decision and reason is recorded.",
    5: "build one task end to end (time-lapse): contract, behavioural tests, reference patch repaired in Docker, mutation-guided strengthening, review.",
    6: "The description is a feature request: motivation, examples and behaviour rules. A lint rejects placement, signature-position and test talk.",
    7: "validate with the organizers' commands: the no-op agent scores 0.0 and the reference solution scores 1.0. (Time-lapse.)",
    8: "Mutation testing with 14 operators, capped and sampled per operator; every survivor is listed and classified.",
    9: "Five tasks of different change kinds and sizes, nop 0.0 and oracle 1.0 for all.",
    10: "A real agent (Claude Code, Claude Sonnet 5.5) was run on the tasks with the same harbor command: reward 1.0 on all five, one attempt each.",
    11: "A candidate that fails a check is replaced automatically, never hand-fixed, with its reason kept; an environment failure stops the run instead.",
    12: "Reproducing without an API key: strict replay of the committed run from a fresh clone, in the container on one Windows host: 194 of 194 model requests matched, task folders identical.",
    13: "Limits, stated plainly. No task file was edited by hand.",
}


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, check=False, **kw)


def duration(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]).stdout.strip()
    return float(out)


def first_change(path: Path) -> float:
    """Time of the first screen change after the recorder flag: the Clear-Host that starts step 1."""
    proc = run(["ffmpeg", "-hide_banner", "-i", str(path), "-vf", "select='gt(scene,0.02)',showinfo", "-an", "-f", "null", "-"])
    times = [float(m.group(1)) for m in re.finditer(r"pts_time:([0-9.]+)", proc.stderr)]
    times = [t for t in times if t > 1.5]
    return times[0] if times else 3.0


def srt_time(t: float) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}".replace(".", ",")


def main() -> None:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted(RAW.glob("demo-2*.mp4"), key=lambda p: p.stat().st_mtime)[-1]
    rows = list(csv.DictReader((RAW / "markers.csv").open(encoding="ascii")))
    marks = [(float(r["seconds"]), int(r["step"]), float(r["speed"]), r["title"]) for r in rows]
    total = duration(raw)
    offset = first_change(raw) - 0.3  # video time of marker time 0
    print(f"raw {raw.name}: {total:.0f}s, marker clock starts at video time {offset:.1f}s, {len(marks)} markers")

    # (video_start, video_end, speed) segments
    # the stretch before the Step 1 banner is the "waiting for the recorder" screen: skip it
    bounds = [(offset, 1.0)] + [(offset + t, s) for t, _, s, _ in marks]
    segs = []
    for i, (start, speed) in enumerate(bounds):
        end = bounds[i + 1][0] if i + 1 < len(bounds) else total
        if end - start > 0.05:
            segs.append((max(start, 0.0), min(end, total), speed))

    # caption timeline in output time
    out_t = 0.0
    step_start_out: dict[int, float] = {}
    seg_out = []
    for a, b, sp in segs:
        seg_out.append((out_t, out_t + (b - a) / sp))
        out_t += (b - a) / sp
    for (a, b, sp), (o0, o1) in zip(segs, seg_out):
        for t, step, speed, title in marks:
            if abs((offset + t) - a) < 0.02 and title not in ("long command (time-lapse)", "normal speed"):
                step_start_out.setdefault(step, o0)
    steps = sorted(step_start_out)
    FINAL.mkdir(exist_ok=True)
    lines = []
    for i, step in enumerate(steps):
        end = step_start_out[steps[i + 1]] if i + 1 < len(steps) else out_t
        if step in CAPTIONS:
            lines.append(f"{len(lines) + 1}\n{srt_time(step_start_out[step])} --> {srt_time(end)}\n{CAPTIONS[step]}\n")
    (FINAL / "tfactory-walkthrough.srt").write_text("\n".join(lines), encoding="utf-8")

    parts = []
    for i, (a, b, sp) in enumerate(segs):
        parts.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=(PTS-STARTPTS)/{sp:g}[s{i}]")
    concat = "".join(f"[s{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=1:a=0[cat]"
    style = "FontName=Arial,FontSize=12,PrimaryColour=&H00FFFFFF&,OutlineColour=&H00000000&,BorderStyle=3,Outline=1,Shadow=0,Alignment=2,MarginV=8"
    tail = (f"[cat]fps=15,scale=1280:624:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:0:black,"
            f"subtitles=tfactory-walkthrough.srt:force_style='{style}'[v]")
    graph = ";".join(parts + [concat, tail])
    script = FINAL / "filter.txt"
    script.write_text(graph, encoding="ascii")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw), "-/filter_complex", "filter.txt",
           "-map", "[v]", "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           "tfactory-walkthrough.mp4"]
    proc = subprocess.run(cmd, cwd=FINAL, capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stderr[-2000:])
        sys.exit(1)
    script.unlink()
    final = FINAL / "tfactory-walkthrough.mp4"
    print(f"wrote {final} ({final.stat().st_size / 1e6:.1f} MB, {duration(final) / 60:.1f} min)")


if __name__ == "__main__":
    main()
