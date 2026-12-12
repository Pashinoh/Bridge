"""DeepSeek AI Music Composer for instrumental Bridge MIDI transitions."""

from __future__ import annotations

import json
import math
import os
import re
import struct
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from engine.contracts import TransitionPlanPayload


@dataclass(frozen=True)
class ComposedNote:
    """Single MIDI note event composed by DeepSeek."""

    channel: int  # 0 = primary melody/chords, 1 = pad/bass
    pitch: int    # MIDI note 36..88
    start_beat: float
    duration_beats: float
    velocity: int


@dataclass(frozen=True)
class DeepSeekComposition:
    """Structured instrumental composition returned by DeepSeek."""

    chords_program: int
    pad_program: int
    bpm: float
    total_beats: int
    notes: list[ComposedNote]
    description: str = ""


def extract_dominant_midi_notes(
    audio_path: Path,
    segment_type: str = "outro",
    window_count: int = 8,
) -> list[int]:
    """Extract dominant MIDI pitches (48..79) from an audio track's intro or outro via FFmpeg + Goertzel."""
    if not audio_path.is_file():
        return []

    sample_rate = 11025
    with tempfile.TemporaryDirectory(prefix="bridge_pitch_") as tmp:
        wav_path = Path(tmp) / "seg.wav"
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
        ]
        if segment_type == "outro":
            cmd.extend(["-sseof", "-10"])
        else:
            cmd.extend(["-ss", "0"])
        cmd.extend(
            [
                "-t",
                "10",
                "-i",
                str(audio_path),
                "-ac",
                "1",
                "-ar",
                str(sample_rate),
                "-f",
                "wav",
                str(wav_path),
            ]
        )
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0 or not wav_path.is_file():
            return []

        with wave.open(str(wav_path), "rb") as wf:
            raw = wf.readframes(wf.getnframes())

    total_samples = len(raw) // 2
    if total_samples < sample_rate:
        return []
    samples = struct.unpack(f"<{total_samples}h", raw)

    # Analyze short 0.15s chunks per window for fast pure-Python Goertzel pitch detection
    chunk_len = min(1600, max(512, total_samples // max(1, window_count)))
    stride = max(1, (total_samples - chunk_len) // max(1, window_count - 1))
    candidate_pitches = list(range(48, 80))  # C3..G5
    coeffs = [
        2.0 * math.cos(2.0 * math.pi * (440.0 * (2.0 ** ((p - 69) / 12.0))) / sample_rate)
        for p in candidate_pitches
    ]

    extracted: list[int] = []
    for w in range(window_count):
        start = min(total_samples - chunk_len, w * stride)
        seg = samples[start : start + chunk_len]
        best_pitch = 60
        best_power = -1.0
        for p, coeff in zip(candidate_pitches, coeffs):
            s_prev = 0.0
            s_prev2 = 0.0
            for x in seg:
                s = (x / 32768.0) + coeff * s_prev - s_prev2
                s_prev2 = s_prev
                s_prev = s
            power = s_prev2 * s_prev2 + s_prev * s_prev - coeff * s_prev * s_prev2
            if power > best_power:
                best_power = power
                best_pitch = p
        extracted.append(best_pitch)

    return extracted


def _build_composer_prompt(
    plan: TransitionPlanPayload,
    song_a_title: str = "Song A",
    song_b_title: str = "Song B",
    outro_notes: list[int] | None = None,
    intro_notes: list[int] | None = None,
) -> str:
    total_beats = max(8, min(32, int(round((plan.duration_seconds / 60.0) * plan.bridge_bpm))))
    outro_hint = ""
    intro_hint = ""
    return (
        "You are an expert instrumental music composer creating a smooth, ear-friendly, "
        "non-vocal instrumental transition bridge between two songs.\n"
        f"Outgoing track: {song_a_title} (BPM={plan.source_bpm or plan.bridge_bpm}, Key={plan.source_key or plan.bridge_key})\n"
        f"{outro_hint}"
        f"Incoming track: {song_b_title} (BPM={plan.target_bpm or plan.bridge_bpm}, Key={plan.target_key or plan.bridge_key})\n"
        f"{intro_hint}"
        f"Target Bridge: BPM={int(round(plan.bridge_bpm))}, Key={plan.bridge_key} {plan.bridge_scale}, "
        f"Style={plan.style.value}, Energy={plan.energy_direction.value}, "
        f"Instruments={', '.join(plan.instruments)}, TotalBeats={total_beats}.\n\n"
        "Return ONLY valid JSON with this exact compact schema (to save tokens):\n"
        "{\n"
        '  "d": "short harmonic plan",\n'
        '  "cp": 0,\n'
        '  "pp": 89,\n'
        '  "n": [[0, 60, 0.0, 2.0, 68]]\n'
        "}\n"
        "Where each item in \"n\" is [channel(0|1), pitch(36..88), start_beat, duration_beats, velocity(32..90)].\n"
        "Rules:\n"
        "- Start by continuing the harmony of Song A's key, then pivot smoothly so the last bars lead into Song B's key.\n"
        "- Use ONLY pitches that belong to the Bridge key/scale given above, so it stays in tune with the songs.\n"
        "- channel 0: gentle electric piano chords & soft arpeggios (pitch 48..79, velocity 45..76).\n"
        "- channel 1: warm bass/pad roots (pitch 36..60, velocity 40..64).\n"
        f"- Spread notes across the WHOLE length: sound must continue until beat {total_beats - 1}; never leave the last third silent.\n"
        f"- Keep all notes within 0.0 <= start_beat < {total_beats} and duration_beats >= 0.5.\n"
        "- Output 20 to 36 notes total. No text outside JSON."
    )


def _ensure_full_coverage(notes: list[ComposedNote], total_beats: int) -> list[ComposedNote]:
    """Tile the composed phrase so sound lasts through the whole Bridge (no silent tail).

    A truncated or sparse LLM answer used to leave the second half silent, which made the
    Bridge seem to vanish right before Song B. Repeat the phrase until the end is covered.
    """
    covered = max(n.start_beat + n.duration_beats for n in notes)
    target = float(total_beats) - 0.5
    if covered >= target:
        return notes

    phrase_len = max(2.0, covered)
    out = list(notes)
    offset = phrase_len
    guard = 0
    while offset < target and guard < 8:
        for n in notes:
            start = n.start_beat + offset
            if start >= float(total_beats) - 0.25:
                continue
            dur = min(n.duration_beats, float(total_beats) - start)
            out.append(
                ComposedNote(
                    channel=n.channel,
                    pitch=n.pitch,
                    start_beat=start,
                    duration_beats=max(0.25, dur),
                    velocity=n.velocity,
                )
            )
        offset += phrase_len
        guard += 1
    return out


def _parse_composition_json(raw: dict[str, Any], plan: TransitionPlanPayload) -> DeepSeekComposition:
    total_beats = max(8, min(32, int(round((plan.duration_seconds / 60.0) * plan.bridge_bpm))))
    chords_prog = max(0, min(127, int(raw.get("cp", raw.get("chords_program", 0)))))
    pad_prog = max(0, min(127, int(raw.get("pp", raw.get("pad_program", 89)))))
    raw_notes = raw.get("n") or raw.get("notes") or []
    parsed: list[ComposedNote] = []

    for item in raw_notes[:96]:
        try:
            if isinstance(item, (list, tuple)) and len(item) >= 5:
                ch = 0 if int(item[0]) == 0 else 1
                pitch = max(36, min(88, int(item[1])))
                start_b = max(0.0, min(float(total_beats - 0.5), float(item[2])))
                dur_b = max(0.25, min(float(total_beats) - start_b, float(item[3])))
                vel = max(32, min(90, int(item[4])))
            elif isinstance(item, dict):
                ch = 0 if int(item.get("channel", 0)) == 0 else 1
                pitch = max(36, min(88, int(item["pitch"])))
                start_b = max(0.0, min(float(total_beats - 0.5), float(item["start_beat"])))
                dur_b = max(0.25, min(float(total_beats) - start_b, float(item.get("duration_beats", 1.5))))
                vel = max(32, min(90, int(item.get("velocity", 64))))
            else:
                continue
            parsed.append(
                ComposedNote(
                    channel=ch,
                    pitch=pitch,
                    start_beat=start_b,
                    duration_beats=dur_b,
                    velocity=vel,
                )
            )
        except (KeyError, TypeError, ValueError):
            continue

    if not parsed:
        raise ValueError("DeepSeek returned no valid MIDI notes.")

    parsed = _ensure_full_coverage(parsed, total_beats)

    return DeepSeekComposition(
        chords_program=chords_prog,
        pad_program=pad_prog,
        bpm=float(plan.bridge_bpm),
        total_beats=total_beats,
        notes=parsed,
        description=str(raw.get("d", raw.get("description", ""))),
    )


def compose_with_deepseek(
    plan: TransitionPlanPayload,
    *,
    api_key: str | None = None,
    base_url: str = "https://api.deepseek.com",
    model: str = "deepseek-chat",
    song_a_title: str = "Song A",
    song_b_title: str = "Song B",
    outro_notes: list[int] | None = None,
    intro_notes: list[int] | None = None,
    timeout_seconds: float = 12.0,
) -> DeepSeekComposition:
    """Call DeepSeek API to compose an instrumental MIDI transition score."""
    key = (api_key or os.getenv("DEEPSEEK_API_KEY", "")).strip()
    if not key:
        raise RuntimeError("DEEPSEEK_API_KEY is not configured.")

    prompt = _build_composer_prompt(
        plan,
        song_a_title=song_a_title,
        song_b_title=song_b_title,
        outro_notes=outro_notes,
        intro_notes=intro_notes,
    )
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You output strictly valid JSON musical scores."},
            {"role": "user", "content": prompt},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.3,
        "max_tokens": 2000,
    }

    with httpx.Client(timeout=timeout_seconds) as client:
        resp = client.post(url, headers=headers, json=payload)
        if resp.status_code != 200:
            raise RuntimeError(f"DeepSeek API returned HTTP {resp.status_code}.")
        data = resp.json()

    content = str(data["choices"][0]["message"]["content"]).strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)

    try:
        parsed_json = json.loads(content)
    except json.JSONDecodeError:
        # Resilient fallback: extract complete [ch, pitch, start, dur, vel] tuples if JSON was slightly truncated
        start = content.find("{")
        end = content.rfind("}")
        if start != -1 and end > start:
            try:
                parsed_json = json.loads(content[start : end + 1])
            except json.JSONDecodeError:
                parsed_json = None
        else:
            parsed_json = None

        if parsed_json is None:
            tuples = re.findall(
                r"\[\s*(\d+)\s*,\s*(\d+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*(\d+)\s*\]",
                content,
            )
            if not tuples:
                raise
            parsed_json = {
                "d": "Extracted harmonic bridge",
                "cp": 0,
                "pp": 89,
                "n": [
                    [int(ch), int(p), float(st), float(dur), int(vel)]
                    for ch, p, st, dur, vel in tuples
                ],
            }

    return _parse_composition_json(parsed_json, plan)


def render_composition_soft_epiano_wav(
    composition: DeepSeekComposition,
    wav_path: Path,
    duration_seconds: float,
    sample_rate: int = 44100,
) -> Path:
    """Pure-Python Electric Piano ADSR renderer for local preview when FluidSynth is absent."""
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    total_frames = int(duration_seconds * sample_rate)
    sec_per_beat = 60.0 / max(40.0, composition.bpm)

    # Accumulate floating-point stereo buffer
    buf = [0.0] * total_frames

    for note in composition.notes:
        freq = 440.0 * (2.0 ** ((note.pitch - 69) / 12.0))
        start_idx = int(note.start_beat * sec_per_beat * sample_rate)
        note_dur_s = note.duration_beats * sec_per_beat
        note_frames = int(note_dur_s * sample_rate)
        end_idx = min(total_frames, start_idx + note_frames)
        if start_idx >= total_frames or end_idx <= start_idx:
            continue

        amp = (note.velocity / 127.0) * (0.14 if note.channel == 0 else 0.10)
        attack_frames = max(1, int(0.025 * sample_rate))
        release_frames = max(1, int(0.18 * sample_rate))
        decay_rate = 2.6 if note.channel == 0 else 0.9

        for idx in range(start_idx, end_idx):
            age_frames = idx - start_idx
            t = age_frames / sample_rate
            if age_frames < attack_frames:
                env = age_frames / attack_frames
            else:
                env = math.exp(-decay_rate * t)
            rem = end_idx - idx
            if rem < release_frames:
                env *= rem / release_frames

            # Warm Rhodes-like tone (fundamental + soft 2nd harmonic, zero harshness)
            wave_val = math.sin(2.0 * math.pi * freq * t) + 0.18 * math.sin(
                4.0 * math.pi * freq * t
            ) * math.exp(-4.0 * t)
            buf[idx] += wave_val * env * amp

    # Soft tanh limiter + global fade-in/out
    fade_in = int(0.4 * sample_rate)
    fade_out = int(1.2 * sample_rate)
    frames = bytearray()
    for i, val in enumerate(buf):
        g = 1.0
        if i < fade_in:
            g = i / max(1, fade_in)
        elif i > total_frames - fade_out:
            g = max(0.0, (total_frames - i) / max(1, fade_out))
        limited = math.tanh(val * g) * 0.75
        pcm = int(max(-1.0, min(1.0, limited)) * 32767)
        frames.extend(struct.pack("<hh", pcm, pcm))

    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))
    return wav_path


@dataclass(frozen=True)
class DJMixPlan:
    """AI-directed audio mixing parameters for blending Song A's outro into Song B's intro."""

    outro_start_s: float = 20.5
    lowpass_a_hz: int = 4200
    lowpass_b_hz: int = 3800
    echo_delay_ms: int = 180
    echo_decay: float = 0.35
    crossfade_s: float = 3.5
    description: str = "Beat-synced instrumental stem crossfade"


def plan_dj_mix_with_deepseek(
    plan: TransitionPlanPayload,
    *,
    api_key: str | None = None,
    base_url: str = "https://api.deepseek.com",
    model: str = "deepseek-chat",
    song_a_title: str = "Song A",
    song_b_title: str = "Song B",
    timeout_seconds: float = 10.0,
) -> DJMixPlan:
    """Ask DeepSeek to choose optimal beat-synced DJ transition parameters for two tracks."""
    key = (api_key or os.getenv("DEEPSEEK_API_KEY", "")).strip()
    if not key:
        return DJMixPlan()

    bpm = max(60.0, float(plan.bridge_bpm or 110.0))
    eighth_note_ms = int(round((60_000.0 / bpm) / 2.0))
    prompt = (
        f"Act as a pro DJ audio engineer. Design a smooth instrumental transition (no synth pad, "
        f"blending vocal-removed Song A outro into vocal-removed Song B intro) for:\n"
        f"Song A: {song_a_title} (BPM={plan.source_bpm or bpm}, Key={plan.source_key or 'unknown'})\n"
        f"Song B: {song_b_title} (BPM={plan.target_bpm or bpm}, Key={plan.target_key or 'unknown'})\n"
        f"Target duration: {plan.duration_seconds}s, eighth-note={eighth_note_ms}ms.\n"
        'Return ONLY compact JSON: {"outro_start_s":20.5,"lowpass_a_hz":4200,"lowpass_b_hz":3800,'
        f'"echo_delay_ms":{eighth_note_ms},"echo_decay":0.32,"crossfade_s":3.5,"d":"short note"}}'
    )
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "Output strictly valid compact JSON."},
            {"role": "user", "content": prompt},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.2,
        "max_tokens": 180,
    }
    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code != 200:
                return DJMixPlan(echo_delay_ms=max(80, min(400, eighth_note_ms)))
            content = str(resp.json()["choices"][0]["message"]["content"]).strip()
            if content.startswith("```"):
                content = re.sub(r"^```(?:json)?\s*", "", content)
                content = re.sub(r"\s*```$", "", content)
            raw = json.loads(content)
        return DJMixPlan(
            outro_start_s=max(16.0, min(23.0, float(raw.get("outro_start_s", 20.5)))),
            lowpass_a_hz=max(2400, min(7000, int(raw.get("lowpass_a_hz", 4200)))),
            lowpass_b_hz=max(2200, min(6500, int(raw.get("lowpass_b_hz", 3800)))),
            echo_delay_ms=max(80, min(420, int(raw.get("echo_delay_ms", eighth_note_ms)))),
            echo_decay=max(0.15, min(0.5, float(raw.get("echo_decay", 0.32)))),
            crossfade_s=max(2.0, min(5.0, float(raw.get("crossfade_s", 3.5)))),
            description=str(raw.get("d", "AI DJ stem mix")),
        )
    except Exception:
        return DJMixPlan(echo_delay_ms=max(80, min(400, eighth_note_ms)))


def render_composition_lush_pad_wav(
    composition: DeepSeekComposition,
    wav_path: Path,
    duration_seconds: float,
    sample_rate: int = 44100,
) -> Path:
    """Render DeepSeek's score as a lush detuned stereo pad (warm sustain, zero ringtone ping)."""
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    total_frames = int(duration_seconds * sample_rate)
    sec_per_beat = 60.0 / max(40.0, composition.bpm)

    buf_l = [0.0] * total_frames
    buf_r = [0.0] * total_frames

    for note in composition.notes:
        base_freq = 440.0 * (2.0 ** ((note.pitch - 69) / 12.0))
        # Keep pad in warm mid-register (avoid piercing highs)
        while base_freq > 520.0:
            base_freq *= 0.5
        start_idx = int(note.start_beat * sec_per_beat * sample_rate)
        note_dur_s = max(1.6, note.duration_beats * sec_per_beat)
        note_frames = int(note_dur_s * sample_rate)
        end_idx = min(total_frames, start_idx + note_frames)
        if start_idx >= total_frames or end_idx <= start_idx:
            continue

        amp = (note.velocity / 127.0) * (0.11 if note.channel == 0 else 0.13)
        attack_frames = max(1, int(0.18 * sample_rate))
        release_frames = max(1, int(0.45 * sample_rate))

        # Slight stereo detune (+0.35% / -0.35%) for warm analog synth-pad width
        f_l = base_freq * 0.9965
        f_r = base_freq * 1.0035

        for idx in range(start_idx, end_idx):
            age_frames = idx - start_idx
            t = age_frames / sample_rate
            if age_frames < attack_frames:
                env = age_frames / attack_frames
            else:
                env = math.exp(-0.55 * t)
            rem = end_idx - idx
            if rem < release_frames:
                env *= rem / release_frames

            s_l = math.sin(2.0 * math.pi * f_l * t) + 0.30 * math.sin(4.0 * math.pi * f_l * t)
            s_r = math.sin(2.0 * math.pi * f_r * t) + 0.30 * math.sin(4.0 * math.pi * f_r * t)
            buf_l[idx] += s_l * env * amp
            buf_r[idx] += s_r * env * amp

    fade_in = int(0.8 * sample_rate)
    fade_out = int(0.6 * sample_rate)
    frames = bytearray()
    for i in range(total_frames):
        g = 1.0
        if i < fade_in:
            g = i / max(1, fade_in)
        elif i > total_frames - fade_out:
            g = max(0.0, (total_frames - i) / max(1, fade_out))
        l_pcm = int(max(-1.0, min(1.0, math.tanh(buf_l[i] * g) * 0.8)) * 32767)
        r_pcm = int(max(-1.0, min(1.0, math.tanh(buf_r[i] * g) * 0.8)) * 32767)
        frames.extend(struct.pack("<hh", l_pcm, r_pcm))

    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))
    return wav_path


@dataclass(frozen=True)
class DJMixPlan:
    """AI-directed audio mixing parameters for blending Song A's outro into Song B's intro."""

    outro_start_s: float = 20.5
    lowpass_a_hz: int = 4200
    lowpass_b_hz: int = 3800
    echo_delay_ms: int = 180
    echo_decay: float = 0.35
    crossfade_s: float = 3.5
    description: str = "Beat-synced instrumental stem crossfade"


def plan_dj_mix_with_deepseek(
    plan: TransitionPlanPayload,
    *,
    api_key: str | None = None,
    base_url: str = "https://api.deepseek.com",
    model: str = "deepseek-chat",
    song_a_title: str = "Song A",
    song_b_title: str = "Song B",
    timeout_seconds: float = 10.0,
) -> DJMixPlan:
    """Ask DeepSeek to choose optimal beat-synced DJ transition parameters for two tracks."""
    key = (api_key or os.getenv("DEEPSEEK_API_KEY", "")).strip()
    if not key:
        return DJMixPlan()

    bpm = max(60.0, float(plan.bridge_bpm or 110.0))
    eighth_note_ms = int(round((60_000.0 / bpm) / 2.0))
    prompt = (
        f"Act as a pro DJ audio engineer. Design a smooth instrumental transition (no synth pad, "
        f"blending vocal-removed Song A outro into vocal-removed Song B intro) for:\n"
        f"Song A: {song_a_title} (BPM={plan.source_bpm or bpm}, Key={plan.source_key or 'unknown'})\n"
        f"Song B: {song_b_title} (BPM={plan.target_bpm or bpm}, Key={plan.target_key or 'unknown'})\n"
        f"Target duration: {plan.duration_seconds}s, eighth-note={eighth_note_ms}ms.\n"
        'Return ONLY compact JSON: {"outro_start_s":20.5,"lowpass_a_hz":4200,"lowpass_b_hz":3800,'
        f'"echo_delay_ms":{eighth_note_ms},"echo_decay":0.32,"crossfade_s":3.5,"d":"short note"}}'
    )
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "Output strictly valid compact JSON."},
            {"role": "user", "content": prompt},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.2,
        "max_tokens": 180,
    }
    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code != 200:
                return DJMixPlan(echo_delay_ms=max(80, min(400, eighth_note_ms)))
            content = str(resp.json()["choices"][0]["message"]["content"]).strip()
            if content.startswith("```"):
                content = re.sub(r"^```(?:json)?\s*", "", content)
                content = re.sub(r"\s*```$", "", content)
            raw = json.loads(content)
        return DJMixPlan(
            outro_start_s=max(16.0, min(23.0, float(raw.get("outro_start_s", 20.5)))),
            lowpass_a_hz=max(2400, min(7000, int(raw.get("lowpass_a_hz", 4200)))),
            lowpass_b_hz=max(2200, min(6500, int(raw.get("lowpass_b_hz", 3800)))),
            echo_delay_ms=max(80, min(420, int(raw.get("echo_delay_ms", eighth_note_ms)))),
            echo_decay=max(0.15, min(0.5, float(raw.get("echo_decay", 0.32)))),
            crossfade_s=max(2.0, min(5.0, float(raw.get("crossfade_s", 3.5)))),
            description=str(raw.get("d", "AI DJ stem mix")),
        )
    except Exception:
        return DJMixPlan(echo_delay_ms=max(80, min(400, eighth_note_ms)))
