"""Cut the short (under two minutes) narrated walkthrough from the raw terminal recording.

    python demo-video/tools/make_short.py [--raw <mp4>] [--markers <csv>] [--out <mp4>]

Defaults: the newest demo-video/raw/demo-2*.mp4, demo-video/raw/markers.csv, and
demo-video/final/tfactory-walkthrough-2min.mp4 (plus a .srt with the narration next to it).

Inputs that do not change between takes: the narration audio in demo-video/short/audio/ (one file per
scene) and the scene table below. Every footage window is derived from markers.csv (step numbers,
time-lapse markers and relative offsets), never from absolute times, so the same command works on any take.

Each scene lasts LEAD + narration + TAIL seconds. Its footage window(s) are fitted into that length: "squeeze" plays a
long stretch faster (a time-lapse, nothing fabricated), "tail"/"head" play the last/first part at normal speed, and a
window that is too short holds its last frame. A caption bar is burned in (same style as assemble_demo.py).
A 2.5 s title card and a 3 s end card (plain text on a dark background) frame the scenes. The script fails if the
result is not shorter than 119.0 s.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # demo-video/
RAW = ROOT / "raw"
SHORT = ROOT / "short"
AUDIO = SHORT / "audio"
LIMIT = 119.0
LEAD, TAIL = 0.3, 1.2                               # silence before / after the narration of each scene
FPS = 15
TITLE = ("tfactory: a task factory for AI coding agents", 2.5)
END = ("github.com/anuragmanik7-rgb/innodata-task-factory", 3.0)
CAPTION_STYLE = ("FontName=Arial,FontSize=12,PrimaryColour=&H00FFFFFF&,OutlineColour=&H00000000&,BorderStyle=3,"
                 "Outline=1,Shadow=0,Alignment=2,MarginV=8")
CARD_STYLE = "FontName=Arial,FontSize=20,PrimaryColour=&H00FFFFFF&,BorderStyle=1,Outline=0,Shadow=0,Alignment=10"  # legacy SSA 10 = middle centre

# A window is (mode, from_ref, to_ref, share). A ref is "step:N:start", "step:N:end" (just before step N+1 clears the
# screen), "tl:N:K:start" / "tl:N:K:end" (the K-th time-lapse of step N: its "long command" and "normal speed"
# markers), optionally with "+s"/"-s" seconds. share = fraction of the scene's length given to this window.
SCENES = [
    {"id": "s1-what", "step": [1], "audio": "s1-what.mp3",
     "caption": "tfactory reads pallets/click 8.5.1 at one pinned commit and builds five checked Harbor feature tasks.",
     "narration": "This is T-factory. It reads the click library at one pinned release, and builds five checked "
                  "feature tasks for testing AI coding agents.",
     "windows": [("tail", "step:1:start", "step:1:end", 1.0)]},
    {"id": "s2-mine-select", "step": [3, 4], "audio": "s2-mine-select.mp3",
     "caption": "mine proposes feature ideas; select keeps the five different and records every decision.",
     "narration": "It mines feature ideas from the code, and a selection gate keeps the five tasks different from "
                  "each other.",
     "windows": [("tail", "step:3:start", "step:3:end", 0.45), ("tail", "step:4:start", "step:4:end", 0.55)]},
    {"id": "s3-build", "step": [5, 6], "audio": "s3-build.mp3",
     "caption": "build (time-lapse): contract, tests, reference solution repaired in Docker, feature-request description.",
     "narration": "Each task is built contract first. Then come the tests, a real reference solution, repaired in "
                  "Docker, and a plain feature-request description.",
     "windows": [("squeeze", "tl:5:0:start", "tl:5:0:end+3", 0.55), ("tail", "step:6:start", "step:6:end", 0.45)]},
    {"id": "s4-harbor", "step": [7], "audio": "s4-harbor.mp3",
     "caption": "The organizers' harbor runs: no-op agent reward 0.0, reference solution (oracle) reward 1.0. (Time-lapse.)",
     "narration": "Next, the organizers' own Harbor checks. An agent that changes nothing scores zero. The reference "
                  "solution scores one, on all five tasks.",
     "windows": [("squeeze", "tl:7:0:start", "tl:7:0:end", 0.2), ("head", "tl:7:0:end", "tl:7:1:start-0.3", 0.3),
                 ("squeeze", "tl:7:1:start", "tl:7:1:end", 0.2), ("tail", "tl:7:1:end", "step:7:end", 0.3)]},
    {"id": "s5-mutation", "step": [8, 9], "audio": "s5-mutation.mp3",
     "caption": "Mutation testing breaks the solution on purpose: 355 of 382 broken versions caught across the five tasks.",
     "narration": "The tests are tested too. The tool breaks the solution on purpose, one small edit at a time. "
                  "Three hundred fifty-five of three hundred eighty-two broken versions were caught.",
     "windows": [("tail", "step:8:start", "step:8:end", 0.5), ("tail", "step:9:start", "step:9:end", 0.5)]},
    {"id": "s6-agent", "step": [10], "audio": "s6-agent.mp3",
     "caption": "Claude Code + Claude Sonnet 5.5: reward 1.0 on all five, one attempt each. Fair tasks; hardness not shown.",
     "narration": "A real agent, Claude Code with Claude Sonnet five point five, solved all five on its first try. "
                  "That shows the tasks are fair, not that they are hard.",
     "windows": [("tail", "step:10:start", "step:10:end", 1.0)]},
    {"id": "s7a-failures", "step": [11], "audio": "s7a-failures.mp3",
     "caption": "A failed candidate is replaced automatically, never fixed by hand; the reason is kept. 13 tried in full, 5 shipped.",
     "narration": "A candidate that fails a check is replaced automatically, never fixed by hand, and the reason is "
                  "kept. Thirteen candidates were tried in full, and five shipped.",
     "windows": [("tail", "step:11:start", "step:11:end", 1.0)]},
    {"id": "s7-replay", "step": [12], "audio": "s7-replay.mp3",
     "caption": "No API key: strict replay from a fresh clone matched 194 of 194 model requests; same task folders. One run: about 10 USD.",
     "narration": "It re-runs with no API key. A strict replay from a fresh clone matched one hundred ninety-four of "
                  "one hundred ninety-four recorded model requests, and rebuilt the same task folders, in a container "
                  "on one Windows machine. One full run costs about ten dollars of model calls: about two dollars per "
                  "finished task.",
     "windows": [("tail", "step:12:start", "step:12:end", 1.0)]},
    {"id": "s8-limits", "step": [13], "audio": "s8-limits.mp3",
     "caption": "Limits: one model family; difficulty not measured; no native Linux or macOS host; no task file edited by hand.",
     "narration": "Limits, stated plainly. One model family generates and reviews. Difficulty is not measured. No "
                  "native Linux or macOS host was tried. And no task file was edited by hand.",
     "windows": [("tail", "step:13:start", "step:13:end", 1.0)]},
]


def run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if proc.returncode != 0:
        print(" ".join(cmd))
        print(proc.stderr[-3000:])
        sys.exit(f"ffmpeg failed (exit {proc.returncode})")
    return proc


def duration(path: Path) -> float:
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]).stdout)


def first_change(path: Path) -> float:
    """Same rule as assemble_demo.py: the first screen change after 1.5 s is the Clear-Host that starts step 1."""
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-threads", "2", "-t", "600", "-i", str(path), "-vf",
                           "select='gt(scene,0.02)',showinfo", "-an", "-f", "null", "-"], capture_output=True, text=True)
    times = [float(m.group(1)) for m in re.finditer(r"pts_time:([0-9.]+)", proc.stderr)]
    times = [t for t in times if t > 1.5]
    return times[0] if times else 3.0


def srt_time(t: float) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}".replace(".", ",")


class Timeline:
    """Video times of the step starts/ends and time-lapse spans, from markers.csv."""

    def __init__(self, markers: Path, offset: float, total: float):
        rows = list(csv.DictReader(markers.open(encoding="ascii")))
        self.step_start: dict[int, float] = {}
        self.tl: dict[int, list[list[float]]] = {}
        for r in rows:
            t, step, speed, title = offset + float(r["seconds"]), int(r["step"]), float(r["speed"]), r["title"]
            if title == "long command (time-lapse)" or speed != 1:
                self.tl.setdefault(step, []).append([t, t])
            elif title == "normal speed":
                self.tl[step][-1][1] = t
            else:
                self.step_start.setdefault(step, t)
        steps = sorted(self.step_start)
        self.step_end = {s: (self.step_start[steps[i + 1]] - 0.3 if i + 1 < len(steps) else total - 0.2)
                         for i, s in enumerate(steps)}
        missing = [n for n in range(1, 14) if n not in self.step_start]
        if missing:
            sys.exit(f"markers.csv has no marker for step(s) {missing}: is the take finished?")

    def ref(self, spec: str) -> float:
        m = re.fullmatch(r"(step:\d+:(?:start|end)|tl:\d+:\d+:(?:start|end))([+-][0-9.]+)?", spec)
        if not m:
            raise ValueError(spec)
        parts = m.group(1).split(":")
        if parts[0] == "step":
            base = (self.step_start if parts[2] == "start" else self.step_end)[int(parts[1])]
        else:
            span = self.tl[int(parts[1])][int(parts[2])]
            base = span[0] if parts[3] == "start" else span[1]
        return base + float(m.group(2) or 0)


def write_card_srt(path: Path, text: str, dur: float) -> None:
    path.write_text(f"1\n{srt_time(0)} --> {srt_time(dur)}\n{text}\n", encoding="utf-8")


def encode_args() -> list[str]:
    return ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-threads", "2"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path)
    ap.add_argument("--markers", type=Path, default=RAW / "markers.csv")
    ap.add_argument("--out", type=Path, default=ROOT / "final" / "tfactory-walkthrough-2min.mp4")
    ap.add_argument("--label", default="", help="extra line on the title card, e.g. DRY RUN for a test take")
    args = ap.parse_args()
    raw = (args.raw or sorted(RAW.glob("demo-2*.mp4"), key=lambda p: p.stat().st_mtime)[-1]).resolve()
    out = args.out.resolve()
    total = duration(raw)
    offset = first_change(raw) - 0.3
    tl = Timeline(args.markers, offset, total)
    print(f"raw {raw.name}: {total:.0f}s, marker clock starts at video time {offset:.1f}s")

    tmp = SHORT / "tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    vlist, alist, srt, resolved = [], [], [], []
    t_out = 0.0

    def card(name: str, text: str, dur: float) -> None:
        nonlocal t_out
        write_card_srt(tmp / f"{name}.srt", text, dur)
        run(["ffmpeg", "-y", "-hide_banner", "-f", "lavfi", "-i", f"color=c=0x101418:s=1280x720:r={FPS}:d={dur}",
             "-vf", f"subtitles={name}.srt:force_style='{CARD_STYLE}'", *encode_args(), f"{name}.mp4"], cwd=tmp)
        run(["ffmpeg", "-y", "-hide_banner", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{dur}",
             f"{name}.wav"], cwd=tmp)
        vlist.append(f"{name}.mp4")
        alist.append(f"{name}.wav")
        t_out += dur

    card("title", TITLE[0] + ("\\N" + args.label if args.label else ""), TITLE[1])
    for sc in SCENES:
        mp3 = AUDIO / sc["audio"]
        if not mp3.exists():
            sys.exit(f"missing narration audio {mp3}")
        a_len = duration(mp3)
        dur = round(LEAD + a_len + TAIL, 3)
        inputs, chains, wins = [], [], []
        for i, (mode, r0, r1, share) in enumerate(sc["windows"]):
            a, b = tl.ref(r0), tl.ref(r1)
            if b - a < 0.2:
                sys.exit(f"{sc['id']}: window {r0}..{r1} is empty ({a:.1f}..{b:.1f})")
            slot = dur * share
            speed = 1.0
            if mode == "squeeze":
                speed = max(1.0, (b - a) / slot)
            elif mode == "tail":
                a = max(a, b - slot)
            elif mode == "head":
                b = min(b, a + slot)
            inputs += ["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(raw)]
            chains.append(f"[{i}:v]setpts=(PTS-STARTPTS)/{speed:.4f},fps={FPS},"
                          f"scale=1280:624:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:0:black,"
                          f"tpad=stop_mode=clone:stop_duration=600,trim=duration={slot:.3f},setpts=PTS-STARTPTS[w{i}]")
            wins.append({"mode": mode, "from": r0, "to": r1, "video_from": round(a, 2), "video_to": round(b, 2),
                         "speed": round(speed, 2), "seconds": round(slot, 2)})
        n = len(chains)
        (tmp / f"{sc['id']}.srt").write_text(f"1\n{srt_time(0)} --> {srt_time(dur)}\n{sc['caption']}\n", encoding="utf-8")
        graph = ";".join(chains) + ";" + "".join(f"[w{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[c];" + \
            f"[c]trim=duration={dur:.3f},subtitles={sc['id']}.srt:force_style='{CAPTION_STYLE}'[v]"
        (tmp / f"{sc['id']}.filter").write_text(graph, encoding="ascii")
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inputs, "-/filter_complex", f"{sc['id']}.filter",
             "-map", "[v]", *encode_args(), f"{sc['id']}.mp4"], cwd=tmp)
        run(["ffmpeg", "-y", "-hide_banner", "-i", str(mp3), "-af",
             f"adelay={int(LEAD * 1000)}:all=1,apad,atrim=0:{dur:.3f}", "-ar", "44100", "-ac", "1", f"{sc['id']}.wav"],
            cwd=tmp)
        vlist.append(f"{sc['id']}.mp4")
        alist.append(f"{sc['id']}.wav")
        srt.append(f"{len(srt) + 1}\n{srt_time(t_out + LEAD)} --> {srt_time(t_out + LEAD + a_len)}\n{sc['narration']}\n")
        resolved.append({"id": sc["id"], "step": sc["step"], "audio": f"audio/{sc['audio']}",
                         "audio_seconds": round(a_len, 2), "scene_seconds": dur, "starts_at": round(t_out, 2),
                         "caption": sc["caption"], "windows": wins})
        print(f"  {sc['id']:<16} {dur:5.1f}s  " + ", ".join(f"{w['mode']} {w['video_from']:.0f}-{w['video_to']:.0f}s x{w['speed']}"
                                                         for w in wins))
        t_out += dur
    card("end", END[0], END[1])

    (tmp / "v.txt").write_text("".join(f"file '{v}'\n" for v in vlist), encoding="ascii")
    (tmp / "a.txt").write_text("".join(f"file '{a}'\n" for a in alist), encoding="ascii")
    run(["ffmpeg", "-y", "-hide_banner", "-f", "concat", "-safe", "0", "-i", "a.txt", "-c", "copy", "audio.wav"], cwd=tmp)
    out.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-hide_banner", "-f", "concat", "-safe", "0", "-i", "v.txt", "-i", "audio.wav", "-map", "0:v",
         "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(out)],
        cwd=tmp)
    out.with_suffix(".srt").write_text("\n".join(srt), encoding="utf-8")
    (SHORT / "scenes.json").write_text(json.dumps({
        "built_from": raw.name, "output": out.name, "lead_seconds": LEAD, "tail_seconds": TAIL,
        "title_card": {"text": TITLE[0], "seconds": TITLE[1]}, "end_card": {"text": END[0], "seconds": END[1]},
        "scenes": resolved}, indent=1), encoding="utf-8")

    final = duration(out)
    streams = run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(out)]).stdout.split()
    print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB, {final:.2f} s, streams: {' '.join(streams)})")
    if "audio" not in streams or "video" not in streams:
        sys.exit("FAIL: output lacks an audio or a video stream")
    if not final < LIMIT:
        sys.exit(f"FAIL: {final:.2f} s is not under {LIMIT} s")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
