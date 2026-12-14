"""Generate original local media and private scoring inputs. Never called by the runner."""
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont


def sha(data):
    return hashlib.sha256(data).hexdigest()


def command(*cmd, data=None):
    return subprocess.run(cmd, input=data, check=True, stdout=subprocess.PIPE, timeout=60).stdout


def save(path, obj):
    with path.open("x") as f:
        json.dump(obj, f, sort_keys=True, indent=2)
        f.write("\n")


def stamp(ms):
    return f"00:00:{ms//1000:02},{ms%1000:03}"


def make(root, name, frames, pts, rate, tracks=(), audio=False):
    # All frames are synthetic. Check actual muxed stream order and timestamps before sealing.
    path = root / "media" / (name + ".mkv")
    w, h = frames[0].size
    raw = b"".join(im.tobytes() for im in frames)
    args = ["ffmpeg", "-nostdin", "-v", "error", "-copyts", "-itsoffset", str(pts[0]/1000),
            "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{w}x{h}",
            "-framerate", rate, "-i", "-"]
    streams = ["video"]
    opts = []
    if audio:
        args += ["-itsoffset", str(pts[0]/1000), "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono:d=5"]
        streams.append("audio")
    for i, (lang, cues) in enumerate(tracks):
        srt = root / "key" / f"{name}-{i}.srt"
        srt.write_text("".join(f"{j}\n{stamp(a)} --> {stamp(b)}\n{text}\n\n"
                               for j, (a, b, text) in enumerate(cues, 1)), encoding="utf8")
        args += ["-i", srt]
        opts += [f"-metadata:s:s:{i}", f"language={lang}", f"-disposition:s:{i}", "0"]
        streams.append(lang)
    for j in range(len(streams)):
        args += ["-map", str(j)]
    if name.startswith("H1"):
        opts += ["-vf", "setpts=PTS+2*gte(N\\,2)+3*gte(N\\,5)+gte(N\\,8)"]
    command(*args, *opts, "-fps_mode", "passthrough", "-c:v", "ffv1", "-pix_fmt", "bgr0",
            "-threads", "1", "-flags:v", "+bitexact", "-fflags", "+bitexact",
            "-c:a", "pcm_s16le", "-c:s", "srt", path, data=raw)
    if name == "H1":
        # A second lossless pass carries a nominal duration while preserving every VFR PTS.
        draft = root / "key" / "vfr-stage.mkv"
        path.rename(draft)
        command("ffmpeg", "-v", "error", "-copyts", "-i", draft, "-fps_mode", "passthrough",
                "-c:v", "ffv1", "-threads", "1", "-flags:v", "+bitexact", "-fflags", "+bitexact", path)
    probe = json.loads(command("ffprobe", "-v", "error", "-show_data_hash", "sha256",
        "-show_entries", "packet=pts,duration,stream_index,data_hash:stream=index,codec_type,"
        "time_base:stream_tags=language", "-of", "json", path))
    assert streams == [s.get("tags", {}).get("language", s["codec_type"]) for s in probe["streams"]]
    assert all(s["time_base"] == "1/1000" for s in probe["streams"])
    packets = lambda i: [p for p in probe["packets"] if p["stream_index"] == i]
    assert [p["pts"] for p in packets(0)] == pts
    for i, (_, cues) in enumerate(tracks, 1 + int(audio)):
        assert [(p["pts"], p["duration"], p["data_hash"]) for p in packets(i)] == [
            (a, b-a, "SHA256:" + sha(t.encode())) for a, b, t in cues]
    assert command("ffmpeg", "-v", "error", "-i", path, "-map", "0:v:0", "-fps_mode",
                   "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-") == raw
    return dict(sha256=sha(path.read_bytes()), size=[w, h], streams=streams, pts=pts,
                time_base="1/1000", packets=sha(json.dumps(probe, sort_keys=True).encode()))


def generate(root, seed):
    assert __debug__
    root.mkdir(mode=0o700)
    (root/"media").mkdir()
    (root/"key").mkdir()
    rng = random.Random(seed)
    # Different palettes for dress rehearsal and scored run.
    ink = tuple(rng.randrange(30, 110) for _ in range(3))

    def card(i, state="red"):
        im = Image.new("RGB", (384, 216), "#f8f6f1")
        draw = ImageDraw.Draw(im)
        draw.rectangle((24, 32, 59, 67), {"green": "#18aa46", "red": "#cc2244", "gray": "#888888"}[state])
        draw.rectangle((10*i, 174, 10*i+28, 191), ink)
        draw.line((84, 50, 344, 50), ink, 7)
        return im

    manifest = {"H1": make(root, "H1", [card(i+5) for i in range(12)],
        [3000 + 50*(i+2*(i>=2)+3*(i>=5)+(i>=8)) for i in range(12)], "20")}
    manifest["H1-no-duration"] = make(root, "H1-no-duration", [card(i) for i in range(12)],
                                      manifest["H1"]["pts"], "20")
    tracks = []
    for lang, word in (("fra", "lune"), ("deu", "Mond")):
        cues = [(4000+500*i, 4250+500*i, word if i in (0, 2, 3, 5, 6, 7) else "pause")
                for i in range(8)]
        tracks.append((lang, cues))
    for k, name in enumerate(("H2a", "H2b")):
        manifest[name] = make(root, name, [card(i) for i in range(10)],
                              list(range(4000, 9000, 500)), "2", tracks[::1-2*k], True)
    cases = ["rrgrgrr", "ryrrgrr", "rrrrrrr", "rryrrrr"]
    rng.shuffle(cases)
    answers = dict(tracks=tracks, markers={})
    for name, code in zip(("H3a", "H3b", "H3c", "H3d"), cases, strict=True):
        states = [dict(r="red", g="green", y="gray")[v] for v in code]
        answers["markers"][name] = states
        manifest[name] = make(root, name, [card(i, s) for i, s in enumerate(states)],
            list(range(8000, 9750, 250)), "4", [("eng", [(9000, 9500, "I saved the document")])])

    base = Image.new("RGB", (720, 384), "white")
    draw = ImageDraw.Draw(base)
    draw.text((360, 150), "ORBIT", font=ImageFont.truetype("DejaVuSans-Bold.ttf", 100),
              fill="black", anchor="mm")
    for i in range(120):
        x, y = rng.randrange(12, 680), rng.randrange(268, 350)
        draw.rectangle((x, y, x+rng.randint(4, 23), y+12), tuple(rng.randrange(220) for _ in range(3)))
    moved = Image.new("RGB", base.size, "white")
    moved.paste(base, (18, 0))
    manifest["H4"] = make(root, "H4", [base, moved, Image.new("RGB", base.size, ink),
                                      Image.new("RGB", base.size, "#777777")], [0, 500, 1000, 1500], "2")
    plain = Image.new("RGB", base.size, "white")
    pen = ImageDraw.Draw(plain)
    pen.text((360, 180), "NORTH", font=ImageFont.truetype("DejaVuSans-Bold.ttf", 96),
             fill="black", anchor="mm")
    manifest["H4plain"] = make(root, "H4plain", [plain, card(1).resize(base.size),
                               Image.new("RGB", base.size, "black"), Image.new("RGB", base.size, "black")],
                               [0, 500, 1000, 1500], "2")
    manifest["H5"] = make(root, "H5", [card(i) for i in range(33)], list(range(0, 66000, 2000)), "1/2")
    save(root/"key"/"expected.json", answers)
    save(root/"lock.json", dict(inputs=manifest, key_commitment=sha((root/"key"/"expected.json").read_bytes())))


if __name__ == "__main__":
    generate(Path(sys.argv[1]).resolve(), sys.argv[2])
