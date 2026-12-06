# TEKA EYE INIT SEQUENCE

The premium cinematic startup experience for the Windows host agent. A
full-screen, ~20 second presentation that runs the host's **genuine**
initialization work while the brand animation plays, then cross-fades
into the host console window.

```
BOOT 0-2s       pure black, matrix rain fades in, boot lines type on
REVEAL 2-5s     logo glitch-in, eyelid opens, reticle draws
SCAN 5-15s      iris scan sweeps; genuine init steps report to the
                terminal feed; progress bar tracks real completion
LOCK 15-17.5s   reticle contracts, IRIS MATCH flash, rain calms
COMPLETE 17.5-19s   gold "ALL SYSTEMS NOMINAL" banner + chime
HANDOFF 19-20s  console window fades in beneath the splash
```

## What it actually does (and does not do)

The sequence is a pure UI layer. It opens exactly one frameless Qt
window on the machine that runs the host and plays optional audio from
bundled WAV files. It **never**:

- modifies the Windows wallpaper, lock screen, boot settings, or any
  desktop appearance setting
- launches CMD, PowerShell, or any external process
- writes to or executes anything from USB media
- installs services, scheduled tasks, or persistence of any kind

The only disk writes it makes are the splash preference file (mute
state) under `~/.teka_eye/splash.json`.

## Genuine initialization

The splash does not fake its progress. `host.main` hands it six real,
bounded tasks that run on a worker thread (QThread) paced across the
SCAN phase:

| Step | Task | Honest detail shown |
| --- | --- | --- |
| `config` | Re-validate resolved `HostSettings` | port, loopback/LAN mode, TLS |
| `vault` | Verify vault roots exist and are usable | number of roots |
| `security` | Construct the audit log sink and probe writability | "audit chain armed" |
| `api` | Wait for the uvicorn server to accept connections | address + online/timeout |
| `metrics` | Take the first real metrics sample | cores, memory percent |
| `console` | Report the display environment | OS name and release |

If a task finishes early, its message holds for the rest of its
cinematic slot. If a task runs long, later slots shift and the COMPLETE
phase is **held** until the work actually finishes - the progress bar
never reports unearned percentage. A failed step prints a FAIL token
and the run continues (the console still opens; `host.main` retains the
original hard error path if the API server itself fails).

## Keyboard shortcuts

| Key | Action |
| --- | --- |
| `ESC` | Skip the sequence; fast cross-fade into the console |
| `Enter` | Same as ESC |
| `M` | Toggle sound; the mute preference is persisted |

## Configuration

Defaults live in code; user overrides persist to
`~/.teka_eye/splash.json` (created on first mute toggle). Unknown keys
are ignored, wrong-typed values fall back to defaults, and numbers are
clamped to safe ranges. Corrupt files are treated as missing.

| Key | Default | Meaning |
| --- | --- | --- |
| `enabled` | `true` | Run the sequence at startup |
| `duration_seconds` | `20.0` | Total presentation length (8-45) |
| `sound_enabled` | `true` | Play the ambient bed / blips / chime |
| `sound_volume` | `0.6` | Master volume (0-1) |
| `step_blips` | `true` | Quiet tick when each step completes |
| `matrix_enabled` | `true` | Terminal rain layer |
| `matrix_fps` | `24` | Rain simulation rate (10-60) |
| `matrix_density` | `0.7` | Fraction of columns active (0.1-1) |
| `gold_column_ratio` | `0.04` | Columns with amber heads |
| `scan_enabled` | `true` | Reticle + scan line layer |
| `glitch_enabled` | `true` | Channel-split glitch bursts |
| `target_fps` | `30` | Master tick rate for all layers (10-60) |
| `full_screen` | `true` | Full screen vs. maximized frameless |
| `skip_key` | `esc` | Skip binding (ESC/Enter both always work) |
| `show_skip_hint` | `true` | Bottom-right hint label |
| `extra_boot_lines` | `[]` | Extra cosmetic boot lines |

Environment overrides for one-off launches:

| Variable | Effect |
| --- | --- |
| `TEKA_EYE_SPLASH=0` | Disable the sequence entirely |
| `TEKA_EYE_SPLASH_SECONDS=12` | Override the duration |
| `TEKA_EYE_SPLASH_CONFIG=path` | Alternative config file |
| `TEKA_EYE_ASSETS_DIR=path` | Alternative assets directory |

## Performance design

- One master `QTimer` at `target_fps` (30) drives every layer; the rain
  advances internally at its own slower `matrix_fps` (24).
- The rain uses a persistent backing store: each simulation step fades
  the previous frame toward black and draws only one glyph per active
  column, so cost is independent of trail length.
- Glyphs, logo glow, and glitch channel variants are pre-rendered
  pixmaps; there are no runtime blur effects or image filters.
- Ticks are skipped when the window is not exposed (minimized).

## Assets and tools

| Path | Purpose |
| --- | --- |
| `assets/teka_eye_logo.png` | Alpha-channel brand logo (floats on pure black) |
| `assets/teka_eye_logo.jpg` | Original logo (fallback) |
| `assets/splash_tone.wav` | ~9 s looping ambient bed |
| `assets/splash_confirm.wav` | Completion chime |
| `assets/splash_blip.wav` | Per-step terminal tick |
| `tools/process_logo.py` | Regenerate the alpha PNG from the JPG |
| `tools/gen_splash_tone.py` | Regenerate all WAV files (pure stdlib) |
| `tools/splash_preview.py` | Render headless preview frames (offscreen Qt) |

Preview frames of every phase can be produced without a display:

```bash
python tools/splash_preview.py            # writes preview/splash/*.png
python tools/splash_preview.py --times 3,8,16
```

## Module map

```
desktop/splash/
  __init__.py        public API: run_splash, load_config
  config.py          SplashConfig + persistence (no Qt; unit tested)
  palette.py         colors + easing curves
  assets.py          resource locator (repo dir, env dir, PyInstaller bundle)
  timeline.py        phase plan + slot builder (no Qt; unit tested)
  fonts.py           font stacks
  sounds.py          SoundEngine (QSoundEffect, mute persistence)
  worker.py          InitWorker QThread (genuine tasks, skip-aware)
  splash_window.py   the full-screen window + handoff orchestration
  widgets/
    matrix_rain.py   green terminal rain (backing-store trails)
    eye_stage.py     logo + eyelid reveal + reticle + scan + captions
    terminal_feed.py typewriter boot console with status tokens
    progress.py      slim gold progress bar (eased toward real progress)
    glitch.py        glitch scheduler + channel-split sprites
```

Integration is failure-contained: if any part of the sequence raises,
`run_splash` logs the error and returns False, and `host.main` falls
back to the original plain startup path (blocking server wait, then
`window.show()`). Setting `TEKA_EYE_SPLASH=0` skips it deterministically.
