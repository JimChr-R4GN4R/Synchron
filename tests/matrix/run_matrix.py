"""Synchron combination matrix: real exports through the patched engine, each output verified.

usage: python run_matrix.py SRC_DIR MEDIA_DIR OUT_DIR [filter]   (SRC_DIR = the repo's src/)
Checks per export: it finishes (or refuses with a clear message where that is the right answer),
the video stream is untouched, the original audio is kept when asked, the dub track has the
expected codec and channel count, and the dub's beeps (2.00 s and 6.00 s in the source) land
where offset / speed / cuts say they should (± 25 ms).
"""
import json, os, subprocess, sys, time, traceback
from multiprocessing import Pool

APP, MEDIA, OUT = (os.path.abspath(x) for x in sys.argv[1:4])
FILTER = sys.argv[4] if len(sys.argv) > 4 else ""
TOL = 0.025      # 25 ms: about half a video frame; lip-sync errors under ~45 ms are not noticeable
ENC2NAME = {"aac_at": "aac", "aac_mf": "aac", "libopus": "opus", "opus": "opus",
            "ac3_fixed": "ac3", "dca": "dts", "libmp3lame": "mp3", "mp2fixed": "mp2", "libvorbis": "vorbis",
            "vorbis": "vorbis", "alac_at": "alac"}
_E = None


def init():
    global _E, m, v, fu, sync_engine, active_cuts
    sys.path.insert(0, APP); os.chdir(APP)
    from synchron.core import codecs as E
    from synchron.core.cuts import active_cuts as active_cuts_
    import synchron.models as m_, synchron.core.video_processor as v_, synchron.core.ffmpeg_utils as fu_
    from synchron.core import sync_engine as se
    _E, m, v, fu, sync_engine, active_cuts = E, m_, v_, fu_, se, active_cuts_
    import logging; logging.disable(logging.CRITICAL)


def probe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=index,codec_type,codec_name,channels,channel_layout,start_time,duration,r_frame_rate"
                        ":format=duration,start_time", "-of", "json", p], capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def beeps(path, stream_idx, start_shift):
    """Times (s, player timeline) where the 1 kHz beeps start in the given audio stream."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-map", f"0:{stream_idx}", "-ac", "1", "-ar", "48000",
                          "-f", "f32le", "-"], capture_output=True).stdout
    a = np.abs(np.frombuffer(raw, np.float32))
    if not len(a):
        return []
    hits = np.flatnonzero(a > 0.12)
    onsets = []
    for h in hits:
        if not onsets or h - onsets[-1] > 24000:
            onsets.append(h)
    out = []
    for h in onsets:   # energy centre of the beep: robust to the speed filter smearing its edges
        lo, hi = max(0, h - 2880), min(len(a), h + 5760)
        e = a[lo:hi].astype(np.float64) ** 2
        e[e < (0.05 ** 2)] = 0
        c = (np.arange(lo, hi) * e).sum() / e.sum() if e.sum() else h
        out.append(c / 48000)
    return [round(float(t) + start_shift, 4) for t in out]


def expected_beeps(prof, cuts, src_beeps):
    plan = sync_engine.build_plan(prof.sync)
    res = []
    for s in src_beeps:
        t = s / plan.tempo + plan.offset_ms / 1000
        for c in cuts:
            if c["src"] <= s:
                t += c["gap_ms"] / 1000
                if c["gap_ms"] < 0 and s < c["src"] - c["gap_ms"] / 1000:   # beep inside removed part
                    t = None; break
        if t is not None and t >= 0:
            res.append(round(t, 4))
    return res


def run(case):
    name, video, dub, cont, codec, sync, cuts, keep, transcode, copy_only = case
    out = os.path.join(OUT, name + "." + cont)
    r = {"name": name, "video": video, "dub": dub, "cont": cont, "codec": codec, "problems": [], "notes": []}
    t0 = time.time()
    try:
        E = _E
        tools = fu.resolve_tools()
        prof = m.SyncProfile(video_path=os.path.join(MEDIA, "videos", video), audio_path=os.path.join(MEDIA, "dubs", dub),
                             sync=m.SyncSettings(**sync, cuts=[dict(c) for c in cuts]),
                             export=m.ExportSettings(container=cont, audio_codec=codec, audio_bitrate="256k",
                                                     keep_original_audio=keep, transcode_video=transcode,
                                                     copy_offset_only=copy_only))
        vi = probe(prof.video_path); di = probe(prof.audio_path)
        vstreams = [s for s in vi["streams"] if s["codec_type"] == "video"]
        vaud = [s for s in vi["streams"] if s["codec_type"] == "audio"]
        daud = [s for s in di["streams"] if s["codec_type"] == "audio"][0]
        src_beeps = beeps(prof.audio_path, daud["index"], 0.0)   # from the dub's first sample, like the waveform
        info = E.probe_audio(prof.audio_path, tools.ffprobe)
        plan = sync_engine.build_plan(prof.sync)
        d = E.audio_decision(prof.audio_path, prof.export, plan, bool(active_cuts(cuts)),
                             tools.ffprobe)
        dec = {"mode": d.mode, "codec": d.codec, "why": d.why}
        vc = E.video_problem(prof.video_path, prof.export, tools.ffprobe)
        if vc:
            dec = {"mode": "refused", "why": "video " + vc}
        r["decision"] = dec["mode"] + ("" if dec["mode"] != "encode" else " " + dec["codec"].key)
        try:
            ex = v.Exporter(tools, stretch_backend="ffmpeg")
            ex.export(prof, out, total_duration=8.0)
        except Exception as exc:
            msg = str(exc).strip().splitlines()[-1][:220] if str(exc).strip() else repr(exc)
            if dec["mode"] == "refused":
                r["status"] = "refused-ok"; r["notes"].append(msg); return r
            r["status"] = "FAIL"; r["problems"].append("export failed: " + msg); return r
        if dec["mode"] == "refused":
            r["problems"].append("should have been refused: " + dec["why"])
        notes = ex.last_notes
        if notes.get("audio_fallback"):
            r["notes"].append("fallback %s -> %s %s" % notes["audio_fallback"])
        o = probe(out)
        os_ = o.get("streams", [])
        ov = [s for s in os_ if s["codec_type"] == "video"]
        oa = [s for s in os_ if s["codec_type"] == "audio"]
        # video
        if len(ov) < 1:
            r["problems"].append("no video stream")
        elif not transcode and ov[0]["codec_name"] != vstreams[0]["codec_name"]:
            r["problems"].append(f"video changed {vstreams[0]['codec_name']} -> {ov[0]['codec_name']}")
        vdur_in = float(vi["format"]["duration"]); vdur_out = float(o["format"]["duration"])
        if transcode and ov and ov[0]["codec_name"] != "h264":
            r["problems"].append(f"re-encoded video is {ov[0]['codec_name']}")
        if notes.get("video_fallback"):
            r["notes"].append("video on CPU after " + notes["video_fallback"])
        if abs(vdur_out - vdur_in) > 1.0:
            r["notes"].append(f"duration {vdur_in:.2f} -> {vdur_out:.2f}")
        # audio tracks
        want_tracks = (len(vaud) if keep else 0) + 1
        if len(oa) != want_tracks:
            r["problems"].append(f"{len(oa)} audio tracks, expected {want_tracks}")
        if not oa:
            r["status"] = "FAIL"; return r
        dubs = oa[0]                      # the dub goes first (default track), originals after it
        osub = [s for s in os_ if s["codec_type"] == "subtitle"]
        isub = [s for s in vi["streams"] if s["codec_type"] == "subtitle"]
        if isub and not osub:
            r["problems"].append(f"subtitles lost ({len(isub)})")
        if keep and vaud and len(oa) >= 2 and oa[1]["codec_name"] != vaud[0]["codec_name"]:
            r["notes"].append(f"original audio {vaud[0]['codec_name']} -> {oa[1]['codec_name']}")
        # dub codec / channels
        if dec["mode"] == "copy":
            want_codec, want_ch = daud["codec_name"], daud["channels"]
        elif dec["mode"] == "encode":
            c = dec["codec"]
            if notes.get("audio_fallback"):
                c = E.BY_KEY["alac" if c.key == "alac-at" else "aac-forced"]
            want_codec = ENC2NAME.get(c.encoder, c.encoder)
            want_ch = E.channel_plan(c, info)[1] or daud["channels"]
        else:
            want_codec, want_ch = None, None
        same = {frozenset(("mp2", "mp3"))}
        if want_codec and dubs["codec_name"] != want_codec and frozenset((dubs["codec_name"], want_codec)) not in same:
            r["problems"].append(f"dub codec {dubs['codec_name']}, expected {want_codec}")
        he_mono = want_ch == 1 and dubs["channels"] == 2 and "he" in (dec.get("codec").key if dec.get("codec") else "")
        if want_ch and dubs["channels"] != want_ch and not he_mono:   # FFmpeg reports mono HE-AAC as 2 channels
            r["problems"].append(f"dub {dubs['channels']}ch, expected {want_ch}")
        r["dub_out"] = f"{dubs['codec_name']} {dubs['channels']}ch {dubs.get('channel_layout','')}"
        # timing
        # players sync by timestamps: measure the dub against the video, allowing for a global shift
        vin_rel = float(vstreams[0].get("start_time") or 0) - min(float(x.get("start_time") or 0) for x in vi["streams"])
        v0 = max(0.0, float(ov[0].get("start_time") or 0) - vin_rel) if ov else 0.0   # (re-encoded MP4 fills the gap with a frame)
        r["video_start_out"] = float(ov[0].get("start_time") or 0) if ov else None
        shift = float(dubs.get("start_time") or 0) - v0
        got = beeps(out, dubs["index"], shift)
        want = expected_beeps(prof, cuts, src_beeps)
        r["beeps"] = (want, got)
        if len(got) != len(want):
            r["problems"].append(f"beeps expected {want}, got {got}")
        else:
            errs = [g - w for g, w in zip(got, want)]
            r["max_err_ms"] = round(max(abs(e) for e in errs) * 1000, 1) if errs else 0
            if errs and max(abs(e) for e in errs) > TOL:
                r["problems"].append(f"timing off: expected {want}, got {got}")
        r["status"] = "FAIL" if r["problems"] else "ok"
    except Exception:
        r["status"] = "FAIL"; r["problems"].append("crash: " + traceback.format_exc().strip().splitlines()[-1])
    finally:
        r["secs"] = round(time.time() - t0, 1)
        if not os.environ.get("KEEP"):
            try:
                os.remove(out)
            except OSError:
                pass
    return r


def cases():
    vids = sorted(os.listdir(os.path.join(MEDIA, "videos")))
    dubs = sorted(os.listdir(os.path.join(MEDIA, "dubs")))
    base_v = "mp4_h264_aac.mp4"
    OFF = dict(offset_ms=300.0)
    MODES = {
        "offset+300": (dict(offset_ms=300.0), []),
        "offset-400": (dict(offset_ms=-400.0), []),
        "fps25to23976": (dict(offset_ms=150.0, enable_fps_conversion=True, audio_fps=25.0, video_fps=24000 / 1001), []),
        "cut+500": (dict(offset_ms=0.0), [{"src": 4.0, "gap_ms": 500.0}]),
        "cut-500": (dict(offset_ms=200.0), [{"src": 4.0, "gap_ms": -500.0}]),
        # 'Preserve voice pitch' off: resampled, so the pitch follows the speed (timing must not change)
        "fps25to23976_pitch": (dict(offset_ms=150.0, enable_fps_conversion=True, audio_fps=25.0,
                                    video_fps=24000 / 1001, preserve_pitch=False), [{"src": 4.0, "gap_ms": 500.0}]),
    }
    out = []
    # A) every video, both containers, keep original or not, copy and re-encode
    for vid in vids:
        for cont in ("mp4", "mkv"):
            for keep in (False, True):
                for mode, sync in (("offset", OFF), ("stretch", dict(offset_ms=100.0, enable_time_stretch=True, stretch_factor=1.01))):
                    out.append((f"A_{vid}_{cont}_{'keep' if keep else 'nokeep'}_{mode}", vid, "ac3_stereo.ac3", cont, "auto",
                                sync, [], keep, False, True))
    # B) every dub, both containers, every sync mode, automatic codec
    for dub in dubs:
        for cont in ("mp4", "mkv"):
            for mode, (sync, cuts) in MODES.items():
                out.append((f"B_{dub}_{cont}_{mode}", base_v, dub, cont, "auto", sync, cuts, False, False, True))
    # C) every codec x source layout x container (speed change forces a re-encode)
    srcs = ["wav_pcm16.wav", "flac_51.flac", "flac_71.flac", "mp3_mono_44k.mp3", "flac_96k_24bit.flac", "aac_22k.m4a",
            "aac_51.m4a", "wav_71.wav"]
    sys.path.insert(0, APP)
    from synchron.core import codecs as E
    for c in E.CODECS:
        for src in srcs:
            for cont in ("mp4", "mkv"):
                out.append((f"C_{c.key}_{src}_{cont}", base_v, src, cont, c.key,
                            dict(offset_ms=250.0, enable_time_stretch=True, stretch_factor=1.002), [], False, False, True))
    # D) re-encoded video
    for vid in ("mp4_h264_aac.mp4", "mkv_2audio_subs.mkv", "avi_mpeg4_mp3.avi", "wmv_wmv2_wma.wmv", "webm_vp9_opus.webm", "mpg_mpeg2_mp2.mpg"):
        for cont in ("mp4", "mkv"):
            out.append((f"D_transcode_{vid}_{cont}", vid, "flac_51.flac", cont, "auto", OFF, [], True, True, True))
    # E) "copy when only the offset changes" turned off, and a specific codec chosen with offset only
    for codec in ("auto", "eac3", "aac-forced", "flac"):
        for cp in (True, False):
            out.append((f"E_{codec}_copyonly{cp}", base_v, "ac3_51.ac3", "mkv", codec, OFF, [], False, False, cp))
    return [c for c in out if FILTER in c[0]]


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    cs = cases()
    print(f"{len(cs)} cases", flush=True)
    res = []
    with Pool(2, initializer=init) as pool:
        for i, r in enumerate(pool.imap_unordered(run, cs, chunksize=2)):
            res.append(r)
            if r["status"] == "FAIL":
                print(f"FAIL {r['name']}: {'; '.join(r['problems'])}", flush=True)
            if (i + 1) % 100 == 0:
                print(f"  {i + 1}/{len(cs)}", flush=True)
    json.dump(res, open(os.path.join(OUT, "results.json"), "w"), indent=1, default=str)
    from collections import Counter
    print(Counter(r["status"] for r in res))
    sys.exit(1 if any(r["status"] == "FAIL" for r in res) else 0)   # a failing case fails CI
