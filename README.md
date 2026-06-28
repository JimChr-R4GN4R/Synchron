# Synchron — Video/Voice Sync

Desktop app to synchronize an MP4 video with an external MP3 dubbing track and export a new file using the dubbed audio.

## Features

- Manual offset (±ms) with ±10 / ±100 ms nudges and frame stepping
- FPS conversion (23.976 / 24 / 25 / 29.97 / 30) with automatic tempo calculation
- Pitch-preserving time-stretch (Rubberband, auto-fallback to FFmpeg `atempo`)
- A/V preview with live offset and drift correction
- Waveform display with draggable offset marker
- Save/load sync profiles (`.synchronproj`)
- Export to MP4/MKV, replace audio or keep original as a 2nd track, optional HW-accelerated transcode

## Requirements

- Python 3.12+
- FFmpeg + FFprobe on `PATH` (or set paths in config)

## Install

```bash
pip install -e .            # core
pip install -e ".[hq]"      # + Rubberband high-quality stretch
```

## Run

```bash
synchron                # via entry point
python -m synchron      # or as a module
```

## Configuration

Defaults: `config/default_config.toml`. Override per-user at the platform config dir
(`<AppConfigLocation>/synchron/config.toml`), e.g. to set FFmpeg paths, logging level,
waveform resolution, stretch backend, and export defaults.

## Layout

```
src/synchron/
  app.py  __main__.py  config.py  logging_setup.py  models.py
  core/      ffmpeg_utils.py  sync_engine.py  audio_processor.py  video_processor.py
  persistence/ project_store.py
  gui/       main_window.py  controls.py  player_widget.py  waveform_widget.py  workers.py
```

## Sync math

- `frames → ms = frames * 1000 / fps`
- FPS tempo = `video_fps / audio_fps` (pitch corrected; e.g. 25→24 fps ≈ 0.96×)
- `+offset` delays the dub (`adelay`); `−offset` trims its head (`atrim`)
