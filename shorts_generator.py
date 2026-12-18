#!/usr/bin/env python3
"""
Craft&Code — YouTube Shorts Video Generator
Automatically converts published research articles into broadcast-quality vertical (9:16, 1080x1920) YouTube Shorts videos.
Features:
- High-res diffusion artwork with cinematic Ken Burns zoom.
- Curated storyboard (Hook -> Craft Origin -> Computational Transition -> Synthesis & CTA).
- Voiceover narration with ambient drone soundtrack.
- Kinetic typographic captions, progress bar, and branding.
- YouTube Shorts SEO package (Title, Description, Hashtags).
"""

import os
import re
import sys
import json
import math
import wave
import struct
import shutil
import tempfile
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT_DIR = Path(__file__).resolve().parent
CONTENT_DIR = ROOT_DIR / "content"
PUBLIC_DIR = ROOT_DIR / "public"
DIST_DIR = ROOT_DIR / "dist"
VIDEOS_DIR = PUBLIC_DIR / "videos"
STORYBOARDS_DIR = ROOT_DIR / "data" / "shorts_storyboards"
FONTS_DIR = Path("/usr/share/fonts")

# Fonts
FONT_BOLD = str(FONTS_DIR / "google-noto/NotoSans-Bold.ttf")
FONT_SERIF = str(FONTS_DIR / "google-noto/NotoSerif-Bold.ttf")

# Video Constants
WIDTH = 1080
HEIGHT = 1920
FPS = 25
SCENE_LEAD_IN_SEC = 0.15
SCENE_TAIL_PAD_SEC = 0.20
MIN_SCENE_DURATION = 1.5

# Color Palette
COLOR_BG_DARK = (14, 13, 12)
COLOR_TEXT_WHITE = (248, 250, 252)
COLOR_TEXT_MUTED = (148, 163, 184)
COLOR_ACCENT_AMBER = (245, 158, 11)
COLOR_ACCENT_CYAN = (6, 182, 212)
COLOR_CARD_BG = (18, 17, 16, 225)
COLOR_CARD_BORDER = (255, 255, 255, 35)

def get_font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()

def wrap_text(text, font, max_width, draw):
    words = text.split()
    lines = []
    current_line = []
    
    for word in words:
        test_line = " ".join(current_line + [word])
        bbox = draw.textbbox((0, 0), test_line, font=font)
        w = bbox[2] - bbox[0]
        if w <= max_width:
            current_line.append(word)
        else:
            if current_line:
                lines.append(" ".join(current_line))
                current_line = [word]
            else:
                lines.append(word)
    if current_line:
        lines.append(" ".join(current_line))
    return lines

def generate_ambient_track(duration_sec, output_path):
    """Synthesizes a rich, meditative ambient drone in E minor."""
    sample_rate = 44100
    n_samples = int(sample_rate * duration_sec)
    
    # E minor harmonics: E2 (82.41), B2 (123.47), E3 (164.81), G3 (196.00), B3 (246.94)
    freqs = [82.41, 123.47, 164.81, 196.00, 246.94]
    
    with wave.open(str(output_path), 'w') as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        
        frames = bytearray()
        for i in range(n_samples):
            t = i / sample_rate
            # Smooth breathing LFO (0.2 Hz)
            lfo = 0.75 + 0.25 * math.sin(2 * math.pi * 0.15 * t)
            
            sample_l = 0.0
            sample_r = 0.0
            
            for idx, f in enumerate(freqs):
                amp = (0.20 / (idx + 1)) * lfo
                sample_l += amp * math.sin(2 * math.pi * f * t)
                sample_r += amp * math.sin(2 * math.pi * f * t + 0.4)
                
            # Subtle warm shimmer
            shimmer = 0.04 * math.sin(2 * math.pi * 329.63 * t) * (0.5 + 0.5 * math.sin(2 * math.pi * 0.3 * t))
            sample_l += shimmer
            sample_r += shimmer
            
            # Fade out at the very end
            fade_dur = min(2.0, duration_sec)
            if fade_dur > 0 and t > duration_sec - fade_dur:
                fade = max(0.0, (duration_sec - t) / fade_dur)
                sample_l *= fade
                sample_r *= fade
                
            val_l = max(-32767, min(32767, int(sample_l * 32767 * 0.55)))
            val_r = max(-32767, min(32767, int(sample_r * 32767 * 0.55)))
            frames.extend(struct.pack('<hh', val_l, val_r))
            
        wav.writeframes(frames)

def normalize_phonetics_tr(text):
    """
    Normalizes foreign terms, abbreviations, numbers, and technical jargon
    into authentic, natural phonetic Turkish spelling for the TTS engine.
    """
    replacements = [
        ("Craft and Code", "Kraft ve Kod"),
        ("Craft & Code", "Kraft ve Kod"),
        ("Craft&Code", "Kraft ve Kod"),
        ("Craft", "Kraft"),
        ("Code", "Kod"),
        ("glitch'i", "gliçi"),
        ("glitch", "gliç"),
        ("Glitch", "Gliç"),
        ("Jacquard", "Jakar"),
        ("Navier-Stokes", "Navye Stoks"),
        ("Navier Stokes", "Navye Stoks"),
        ("Raymarching", "Reymarçing"),
        ("raymarching", "reymarçing"),
        ("caustics", "kostik"),
        ("Caustics", "Kostik"),
        ("METAFONT", "Metafont"),
        ("3D", "üç boyutlu"),
        ("3d", "üç boyutlu"),
        ("Wabi-Sabi", "Vabi Sabi"),
        ("wabi-sabi", "vabi sabi"),
        ("Wabi Sabi", "Vabi Sabi"),
        ("Sidewalk Kintsukuroi", "Saydvolk Kintsukuroi"),
        ("Sidewalk", "Saydvolk"),
        ("Peter Lu", "Piitır Lu"),
        ("Sougwen Chung", "Sovgen Çang"),
        ("Natsai Audrey Chieza", "Natsai Odri Çieza"),
        ("Faber Futures", "Feybır Fyüçırs"),
        ("Streptomyces coelicolor", "Streptomiçes selikolor"),
        ("Streptomyces", "Streptomiçes"),
        ("Rubia tinctorum", "Rubya tinktorum"),
        ("Harry Bertoia", "Heri Bertoya"),
        ("Sonambient", "Sonambiyent"),
        ("IRCAM", "İrkam"),
        ("Modalys", "Modalis"),
        ("Chladni", "Kladni"),
        ("Zimoun", "Zimun"),
        ("DOBAG", "Dobag"),
        ("G3DP", "Ge üç de pe"),
        ("Studio RAP", "Stüdyo Rap"),
        ("ETH Zürih", "E te ha Zürih"),
        ("EPFL", "E pe fe le"),
        ("Anni Albers", "Ani Albers"),
        ("Ada Lovelace", "Eyda Lavleys"),
        ("Phillip Stearns", "Filip Störns"),
        ("Rachel Sussman", "Reyçıl Sasman"),
        ("Rosa Menkman", "Roza Menkman"),
        ("Bouke de Vries", "Buke dö Vris"),
        ("Neri Oxman", "Neri Oksman"),
        ("Angelo Barovier", "Ancelo Baroviyer"),
        ("p5.js", "pe beş cey es"),
        ("GLSL shader", "grafik şeydır"),
        ("GLSL", "ce el es el"),
        ("shader", "şeydır"),
        ("MIT", "Em Ay Ti"),
        ("pH", "pe haş"),
        ("Al³⁺", "alüminyum şapı"),
        ("Fe²⁺", "demir tuzu"),
        ("Cu²⁺", "bakır tuzu"),
        ("1100°C", "bin yüz derece"),
        ("1000°C", "bin derece"),
        ("650°C", "altı yüz elli derece"),
        ("15. yüzyıl", "on beşinci yüzyıl"),
        ("15. Yüzyıl", "on beşinci yüzyıl"),
        ("13. yüzyıl", "on üçüncü yüzyıl"),
        ("13. Yüzyıl", "on üçüncü yüzyıl"),
        ("16. yüzyıl", "on altıncı yüzyıl"),
        ("18. yüzyıl", "on sekizinci yüzyıl"),
        ("15.", "on beşinci"),
        ("13.", "on üçüncü"),
        ("1804'te", "bin sekiz yüz dörtte"),
        ("1804", "bin sekiz yüz dört"),
        ("1450'lerde", "bin dört yüz ellilerde"),
        ("1291'de", "bin iki yüz doksan birde"),
        ("1299", "bin iki yüz doksan dokuz"),
        ("1251", "bin iki yüz elli bir"),
        ("1155", "bin yüz elli beş"),
        ("1981'de", "bin dokuz yüz seksen birde"),
        ("2007'de", "iki bin yedide"),
        ("2011'de", "iki bin on birde"),
        ("2023'te", "iki bin yirmi üçte"),
        ("7 eksenli", "yedi eksenli"),
        ("7 eksen", "yedi eksen"),
        ("8-bit", "sekiz bit"),
        ("AxiDraw", "Aksi Drov"),
        ("YouTube", "Yuutub"),
        ("Shorts", "Şorts"),
        ("point cloud", "nokta bulutu"),
        ("SID", "sid"),
    ]
    for old, new in replacements:
        text = text.replace(old, new)
    return text

EDGE_TTS_BIN = ROOT_DIR / ".venv" / "bin" / "edge-tts"
PIPER_BIN = ROOT_DIR / ".venv" / "bin" / "piper"
PIPER_MODEL = ROOT_DIR / "models" / "tr_TR-dfki-medium.onnx"

DEFAULT_VOICE_ID = "belgesel-erkek"

VOICE_PRESETS = {
    "belgesel-erkek": {
        "id": "belgesel-erkek",
        "label": "🎙️ Belgeselci Erkek — Tok & Dengeli",
        "gender": "Erkek",
        "edge_voice": "tr-TR-AhmetNeural",
        "pitch": "-2Hz",
        "rate": "-2%",
        "volume": "+10%",
        "words_per_sec": 2.00,
        "ffmpeg_af": "bass=g=3:f=110,equalizer=f=3500:t=q:w=1.0:g=-1.5,acompressor=threshold=-16dB:ratio=2.5:attack=20:release=150,volume=1.15",
        "description": "Sıcak, tok ve güven veren klasik belgesel anlatımı.",
    },
    "neseli-bayan": {
        "id": "neseli-bayan",
        "label": "😊 Neşeli Bayan — Enerjik & Sıcak",
        "gender": "Bayan",
        "edge_voice": "tr-TR-EmelNeural",
        "pitch": "+7Hz",
        "rate": "+5%",
        "volume": "+10%",
        "words_per_sec": 2.30,
        "ffmpeg_af": "equalizer=f=220:t=q:w=1.2:g=1.5,treble=g=2.0:f=4800,acompressor=threshold=-16dB:ratio=2.5:attack=20:release=150,volume=1.15",
        "description": "Canlı, gülümseyen ve merak uyandıran kadın anlatıcı.",
    },
    "kurator-bayan": {
        "id": "kurator-bayan",
        "label": "🏛️ Küratör Bayan — Zarif & Akıcı",
        "gender": "Bayan",
        "edge_voice": "tr-TR-EmelNeural",
        "pitch": "+1Hz",
        "rate": "-2%",
        "volume": "+10%",
        "words_per_sec": 2.10,
        "ffmpeg_af": "equalizer=f=240:t=q:w=1.2:g=1.2,equalizer=f=3600:t=q:w=1.0:g=-1.0,acompressor=threshold=-16dB:ratio=2.5:attack=20:release=150,volume=1.15",
        "description": "Müze ve sergi rehberi havasında duru kadın sesi.",
    },
    "masalsi-bayan": {
        "id": "masalsi-bayan",
        "label": "✨ Hikâye Anlatıcısı Bayan — Yumuşak & Şiirsel",
        "gender": "Bayan",
        "edge_voice": "tr-TR-EmelNeural",
        "pitch": "-3Hz",
        "rate": "-5%",
        "volume": "+10%",
        "words_per_sec": 1.95,
        "ffmpeg_af": "bass=g=2:f=150,equalizer=f=3800:t=q:w=1.0:g=-1.5,acompressor=threshold=-16dB:ratio=2.5:attack=20:release=150,volume=1.15",
        "description": "Masalsı, yumuşak ve duygusal hikâye anlatımı.",
    },
    "hikayeci-erkek": {
        "id": "hikayeci-erkek",
        "label": "📖 Derin Anlatıcı Erkek — Gizemli & Ağırlıklı",
        "gender": "Erkek",
        "edge_voice": "tr-TR-AhmetNeural",
        "pitch": "-6Hz",
        "rate": "-6%",
        "volume": "+10%",
        "words_per_sec": 1.88,
        "ffmpeg_af": "bass=g=4:f=100,equalizer=f=3400:t=q:w=1.0:g=-2.0,acompressor=threshold=-16dB:ratio=2.5:attack=20:release=150,volume=1.15",
        "description": "Ağırbaşlı, gizemli ve derin sinematik ton.",
    },
    "dinamik-erkek": {
        "id": "dinamik-erkek",
        "label": "⚡ Dinamik Sunucu Erkek — Canlı & Akıcı",
        "gender": "Erkek",
        "edge_voice": "tr-TR-AhmetNeural",
        "pitch": "+4Hz",
        "rate": "+5%",
        "volume": "+10%",
        "words_per_sec": 2.22,
        "ffmpeg_af": "bass=g=1.5:f=130,treble=g=1.8:f=4500,acompressor=threshold=-16dB:ratio=2.5:attack=20:release=150,volume=1.15",
        "description": "Tempolu, modern ve yüksek enerjili anlatım.",
    },
}


def get_voice_preset(voice_id=None):
    """Returns the voice preset dictionary matching voice_id, falling back to DEFAULT_VOICE_ID."""
    key = str(voice_id or "").strip()
    if key in VOICE_PRESETS:
        return VOICE_PRESETS[key]
    return VOICE_PRESETS[DEFAULT_VOICE_ID]


def list_voice_presets():
    """Returns serializable Shorts voice preset metadata for Studio UI selectors."""
    return [
        {
            "id": p["id"],
            "label": p["label"],
            "gender": p["gender"],
            "edge_voice": p["edge_voice"],
            "words_per_sec": p["words_per_sec"],
            "description": p["description"],
        }
        for p in VOICE_PRESETS.values()
    ]


def synthesize_voice_preview(voice_id=None, sample_text=None):
    """Synthesizes a temporary MP3 preview for the chosen voice preset and returns raw MP3 bytes."""
    preset = get_voice_preset(voice_id)
    text = str(sample_text or "").strip() or (
        "Merhaba, Craft ve Code atölyesine hoş geldiniz. Bugün kadim zanaatların gizli hikâyesini keşfediyoruz."
    )
    phonetic_text = normalize_phonetics_tr(text)
    if not EDGE_TTS_BIN.exists():
        raise RuntimeError("Edge-TTS ikili dosyası bulunamadı.")

    with tempfile.TemporaryDirectory(prefix="voice_preview_") as td:
        mp3_temp = Path(td) / "preview_raw.mp3"
        mp3_out = Path(td) / "preview_eq.mp3"
        cmd = [
            str(EDGE_TTS_BIN),
            "--voice", preset["edge_voice"],
            "--pitch", preset["pitch"],
            "--rate", preset["rate"],
            "--volume", preset["volume"],
            "--text", phonetic_text,
            "--write-media", str(mp3_temp),
        ]
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=20)
        if res.returncode != 0 or not mp3_temp.exists() or mp3_temp.stat().st_size <= 500:
            err = res.stderr.decode("utf-8", errors="ignore").strip()
            raise RuntimeError(f"Ses önizlemesi oluşturulamadı: {err or 'Bağlantı hatası'}")

        cmd_conv = [
            "ffmpeg", "-y", "-i", str(mp3_temp),
            "-af", preset["ffmpeg_af"],
            "-c:a", "libmp3lame", "-b:a", "128k",
            str(mp3_out),
        ]
        subprocess.run(cmd_conv, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return mp3_out.read_bytes()


def _finalize_speech_audio(src_path, af_chain, output_path):
    """Applies EQ/compression and trims dead leading/trailing silence so scene duration matches spoken audio."""
    trim_filter = (
        f"{af_chain},"
        "silenceremove=start_periods=1:start_duration=0:start_threshold=-50dB,"
        "areverse,"
        "silenceremove=start_periods=1:start_duration=0:start_threshold=-50dB,"
        "areverse"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(src_path), "-af", trim_filter, str(output_path)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if not output_path.exists() or get_audio_duration(output_path) < 0.3:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(src_path), "-af", af_chain, str(output_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def synthesize_speech(text, output_path, voice_id=None):
    """
    Synthesizes expressive Turkish narration using the selected VOICE_PRESETS profile.
    1. Primary Engine: Microsoft Neural Voice (Edge-TTS with preset pitch, rate & EQ).
    2. Fallback Engine: Piper Neural TTS (offline ONNX model: tr_TR-dfki-medium).
    """
    preset = get_voice_preset(voice_id)
    phonetic_text = normalize_phonetics_tr(text)

    # 1. Primary Engine: Microsoft Neural Voice
    if EDGE_TTS_BIN.exists():
        try:
            mp3_temp = output_path.with_suffix(".mp3")
            cmd = [
                str(EDGE_TTS_BIN),
                "--voice", preset["edge_voice"],
                "--pitch", preset["pitch"],
                "--rate", preset["rate"],
                "--volume", preset["volume"],
                "--text", phonetic_text,
                "--write-media", str(mp3_temp)
            ]
            res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=20)
            if res.returncode == 0 and mp3_temp.exists() and mp3_temp.stat().st_size > 500:
                _finalize_speech_audio(mp3_temp, preset["ffmpeg_af"], output_path)
                if mp3_temp.exists():
                    mp3_temp.unlink()
                print(f"    ✓ Voice generated with {preset['label']} ({preset['edge_voice']})")
                return
        except Exception as ee:
            print(f"    [Edge-TTS Notice] {ee}, attempting local fallback...")

    # 2. Offline Fallback Engine: Piper Neural TTS
    if PIPER_BIN.exists() and PIPER_MODEL.exists():
        try:
            raw_temp = output_path.with_name(f"raw_piper_{output_path.name}")
            cmd_piper = [
                str(PIPER_BIN),
                "-m", str(PIPER_MODEL),
                "--length-scale", "1.02",
                "-f", str(raw_temp)
            ]
            res = subprocess.run(
                cmd_piper,
                input=phonetic_text.encode("utf-8"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=30
            )
            if res.returncode == 0 and raw_temp.exists() and raw_temp.stat().st_size > 1000:
                piper_af = "bass=g=4:f=110,equalizer=f=3200:t=q:w=1.0:g=-2,acompressor=threshold=-15dB:ratio=3:attack=15:release=120,volume=1.2"
                _finalize_speech_audio(raw_temp, piper_af, output_path)
                if raw_temp.exists():
                    raw_temp.unlink()
                print("    ✓ Voice generated with Piper Neural TTS fallback")
                return
        except Exception as pe:
            print(f"    [Piper Error] {pe}")

    raise RuntimeError("Hiçbir doğal ses motoru çalıştırılamadı! Lütfen internet bağlantısını veya model dosyalarını kontrol edin.")

def get_audio_duration(filepath):
    """Retrieves duration of audio file via ffmpeg."""
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(filepath)
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        return float(res.stdout.strip())
    except Exception:
        return 5.0

def create_base_canvas(image_path):
    """Scales and crops the article cover image to vertical 1080x1920."""
    try:
        img = Image.open(image_path).convert("RGB")
    except Exception:
        img = Image.new("RGB", (WIDTH, HEIGHT), COLOR_BG_DARK)
        
    iw, ih = img.size
    target_ratio = WIDTH / HEIGHT
    img_ratio = iw / ih
    
    if img_ratio > target_ratio:
        new_w = int(ih * target_ratio)
        offset_x = (iw - new_w) // 2
        img = img.crop((offset_x, 0, offset_x + new_w, ih))
    else:
        new_h = int(iw / target_ratio)
        offset_y = (ih - new_h) // 2
        img = img.crop((0, offset_y, iw, offset_y + new_h))
        
    return img.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)

def _fit_wrapped_text(text, font_path, max_width, draw, start_size, min_size, max_lines, line_gap_ratio=1.28):
    """Scales font size down until text fits within max_lines without dropping lines."""
    size = start_size
    chosen_font = get_font(font_path, min_size)
    chosen_lines = []
    chosen_size = min_size

    while size >= min_size:
        font = get_font(font_path, size)
        lines = wrap_text(text, font, max_width, draw)
        too_wide = any(
            (draw.textbbox((0, 0), ln, font=font)[2] - draw.textbbox((0, 0), ln, font=font)[0]) > max_width
            for ln in lines
        )
        chosen_font = font
        chosen_lines = lines
        chosen_size = size
        if len(lines) <= max_lines and not too_wide:
            break
        size -= 2

    step = max(int(chosen_size * line_gap_ratio), chosen_size + 8)
    return chosen_font, chosen_lines, step


def render_scene_overlay(scene_num, total_scenes, category, headline, quote_text, cta_mode=False):
    """Creates a transparent 1080x1920 PNG overlay with badges, text, and captions."""
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Measure Top Editorial Brand Badge first
    badge_y = 120
    badge_text = f"✦ CRAFT & CODE  •  {category.upper()}"
    badge_size = 26
    font_badge = get_font(FONT_BOLD, badge_size)
    while badge_size > 16:
        font_badge = get_font(FONT_BOLD, badge_size)
        bb = draw.textbbox((0, 0), badge_text, font=font_badge)
        if (bb[2] - bb[0] + 50) <= (WIDTH - 80):
            break
        badge_size -= 2

    bbox = draw.textbbox((0, 0), badge_text, font=font_badge)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    bw = tw + 50
    bh = max(48, th + 24)
    bx = (WIDTH - bw) // 2

    # Measure Headline / Hook Banner (never drop lines!)
    font_headline, head_lines, head_step = _fit_wrapped_text(
        headline, FONT_SERIF, 940, draw, start_size=54, min_size=30, max_lines=3, line_gap_ratio=1.28
    )
    if len(head_lines) > 3:
        font_headline, head_lines, head_step = _fit_wrapped_text(
            headline, FONT_SERIF, 940, draw, start_size=28, min_size=24, max_lines=4, line_gap_ratio=1.26
        )
    head_y = badge_y + bh + 40

    # Measure Bottom Kinetic Captions Glass Card (never drop lines!)
    card_margin = 60
    card_w = WIDTH - (card_margin * 2)
    font_body, body_lines, body_step = _fit_wrapped_text(
        quote_text, FONT_BOLD, card_w - 70, draw, start_size=36, min_size=24, max_lines=5, line_gap_ratio=1.48
    )
    card_h = max(220, len(body_lines) * body_step + 70)
    footer_y = 1755
    card_y = max(880, min(1320, footer_y - card_h - 36))

    # 1. Top Cinematic Gradient (Dark vignette sized to cover full headline)
    top_grad_h = min(HEIGHT // 2, max(460, head_y + len(head_lines) * head_step + 80))
    for y in range(top_grad_h):
        alpha = int(230 * (1 - (y / top_grad_h) ** 1.3))
        draw.line([(0, y), (WIDTH, y)], fill=(12, 11, 10, alpha))

    # 2. Bottom Cinematic Gradient (Dark vignette sized to cover caption card)
    bot_grad_start = min(1150, card_y - 140)
    bot_span = max(1, HEIGHT - bot_grad_start)
    for y in range(bot_grad_start, HEIGHT):
        ratio = (y - bot_grad_start) / bot_span
        alpha = int(245 * (ratio ** 1.2))
        draw.line([(0, y), (WIDTH, y)], fill=(12, 11, 10, alpha))

    # 3. Draw Top Editorial Brand Badge
    draw.rounded_rectangle(
        [bx, badge_y, bx + bw, badge_y + bh],
        radius=bh // 2,
        fill=(20, 19, 18, 220),
        outline=(245, 158, 11, 180),
        width=2,
    )
    draw.text(
        (bx + 25 - bbox[0], badge_y + (bh - th) // 2 - bbox[1]),
        badge_text,
        fill=COLOR_ACCENT_AMBER,
        font=font_badge,
    )

    # 4. Draw All Headline Lines
    cur_hy = head_y
    for line in head_lines:
        lbox = draw.textbbox((0, 0), line, font=font_headline)
        lw = lbox[2] - lbox[0]
        draw.text(((WIDTH - lw) // 2 - lbox[0], cur_hy), line, fill=COLOR_TEXT_WHITE, font=font_headline)
        cur_hy += head_step

    # 5. Rounded glassmorphism card + All Caption Lines
    draw.rounded_rectangle(
        [card_margin, card_y, card_margin + card_w, card_y + card_h],
        radius=20,
        fill=COLOR_CARD_BG,
        outline=COLOR_CARD_BORDER,
        width=2,
    )
    draw.rounded_rectangle([card_margin, card_y, card_margin + 8, card_y + card_h], radius=4, fill=COLOR_ACCENT_AMBER)

    text_y = card_y + 35
    for idx, bline in enumerate(body_lines):
        text_color = COLOR_ACCENT_AMBER if (idx == 0 or idx == len(body_lines) - 1) else COLOR_TEXT_WHITE
        draw.text((card_margin + 35, text_y), bline, fill=text_color, font=font_body)
        text_y += body_step

    # 6. Call to Action / Footer Branding
    font_footer = get_font(FONT_BOLD, 26)
    if cta_mode:
        cta_str = "👉 Araştırmanın Tamamı: rkiritoglu.github.io/Craft-Code"
        cbox = draw.textbbox((0, 0), cta_str, font=font_footer)
        draw.text(((WIDTH - (cbox[2] - cbox[0])) // 2, footer_y), cta_str, fill=COLOR_ACCENT_CYAN, font=font_footer)
    else:
        ft_str = "CRAFT & CODE  |  BİLİM • ZANAAT • ALGORİTMA"
        fbox = draw.textbbox((0, 0), ft_str, font=font_footer)
        draw.text(((WIDTH - (fbox[2] - fbox[0])) // 2, footer_y), ft_str, fill=COLOR_TEXT_MUTED, font=font_footer)

    # 7. Progress Bar at bottom
    bar_y = 1860
    bar_h = 8
    draw.rectangle([card_margin, bar_y, WIDTH - card_margin, bar_y + bar_h], fill=(255, 255, 255, 40))
    progress_w = int((WIDTH - card_margin * 2) * (scene_num / total_scenes))
    draw.rectangle([card_margin, bar_y, card_margin + progress_w, bar_y + bar_h], fill=COLOR_ACCENT_AMBER)

    return overlay

def parse_article_markdown(filepath):
    """Parses frontmatter and content from markdown file."""
    text = filepath.read_text(encoding="utf-8")
    fm = {}
    content = text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            fm_text = parts[1]
            content = parts[2]
            for line in fm_text.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    fm[k.strip()] = v.strip().strip('"').strip("'")
    return fm, content

def _complete_caption_text(text, max_chars=190):
    """Keeps caption complete without mid-word truncation or trailing ellipsis."""
    s = " ".join(str(text or "").split()).strip()
    if not s or len(s) <= max_chars:
        return s
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", s) if part.strip()]
    acc = ""
    for sent in sentences:
        candidate = f"{acc} {sent}".strip() if acc else sent
        if len(candidate) <= max_chars:
            acc = candidate
        else:
            break
    if acc:
        return acc
    if ";" in s:
        first_clause = s.split(";", 1)[0].strip().rstrip(",;:-")
        if first_clause and len(first_clause) <= max_chars:
            return first_clause if first_clause.endswith((".", "!", "?")) else f"{first_clause}."
    cut = s[:max_chars - 1].rsplit(" ", 1)[0].strip(" ,;:-")
    return f"{cut}." if cut else s[:max_chars]


def format_youtube_shorts_title(clean_title):
    """Formats YouTube Shorts title within YouTube's 100-char limit without cutting words."""
    t = " ".join(str(clean_title or "").split()).strip()
    if not t:
        return "Craft&Code #Shorts"
    if len(f"{t} | Craft&Code #Shorts") <= 100:
        return f"{t} | Craft&Code #Shorts"
    if len(f"{t} | #Shorts") <= 100:
        return f"{t} | #Shorts"
    if len(f"{t} #Shorts") <= 100:
        return f"{t} #Shorts"
    if ":" in t:
        prefix, suffix = [p.strip() for p in t.split(":", 1)]
        if len(f"{suffix} | Craft&Code #Shorts") <= 100:
            return f"{suffix} | Craft&Code #Shorts"
        if len(f"{prefix} | Craft&Code #Shorts") <= 100:
            return f"{prefix} | Craft&Code #Shorts"
    cut = t[:91].rsplit(" ", 1)[0].strip(" :,-—|")
    return f"{cut or t[:91]} #Shorts"


def _heal_truncated_scenes(raw_scenes, default_scenes):
    """Repairs older saved storyboards clipped by legacy [:44]/[:48]/[:115] slices."""
    healed = []
    for idx, sc in enumerate(raw_scenes):
        if not isinstance(sc, dict):
            continue
        sc_copy = dict(sc)
        if idx < len(default_scenes):
            def_sc = default_scenes[idx]
            cur_h = str(sc_copy.get("headline") or "").strip()
            def_h = str(def_sc.get("headline") or "").strip()
            if cur_h and len(cur_h) in (40, 44, 48) and len(def_h) > len(cur_h) and def_h.startswith(cur_h):
                sc_copy["headline"] = def_h
            cur_c = str(sc_copy.get("caption") or "").strip()
            def_c = str(def_sc.get("caption") or "").strip()
            if cur_c.endswith("...") and len(cur_c) in (113, 118) and def_c.startswith(cur_c[:-3]):
                sc_copy["caption"] = def_c
        healed.append(sc_copy)
    return healed


def _extract_prose_chunks(content):
    """Extracts clean Turkish narrative sentences grouped under H2 sections for 6-scene fallback storyboards."""
    cleaned = re.sub(r"^---\s*\n.*?\n---\s*\n", "", content or "", flags=re.DOTALL)
    cleaned = re.sub(r"```[\s\S]*?```", " ", cleaned)
    cleaned = re.sub(r":::[a-zA-Z0-9_-]*", " ", cleaned)
    sections = []
    cur_title = ""
    cur_lines = []
    for line in cleaned.splitlines():
        st = line.strip()
        if not st or st.startswith("![") or st.startswith("|") or st in ("---", "***"):
            continue
        m_h2 = re.match(r"^##\s+(.+)$", st)
        if m_h2:
            if cur_lines:
                sections.append((cur_title, " ".join(cur_lines)))
                cur_lines = []
            cur_title = re.sub(r"^\d+\.\s*", "", m_h2.group(1).strip())
            continue
        if st.startswith("#"):
            continue
        plain = re.sub(r"\*\*|\*|`|\[([^\]]+)\]\([^)]+\)", lambda m: m.group(1) if m.group(1) else "", st)
        plain = re.sub(r"^>\s*", "", plain).strip()
        if len(plain) > 35:
            cur_lines.append(plain)
    if cur_lines:
        sections.append((cur_title, " ".join(cur_lines)))
    return sections


def _pick_spoken_excerpt(text, target_words=16):
    """Picks 1-2 crisp complete sentences totaling close to target_words (~8-9s spoken per scene)."""
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", " ".join(str(text or "").split())) if len(s.strip()) > 12]
    if not sents:
        return ""
    chosen = []
    words = 0
    for s in sents:
        sw = len(s.split())
        if chosen and words + sw > target_words + 6:
            if words < target_words - 4:
                clauses = re.split(r"[;:]\s+", s)
                if len(clauses) > 1 and words + len(clauses[0].split()) <= target_words + 8:
                    chosen.append(clauses[0].rstrip(",;:") + ".")
            break
        if not chosen and sw > target_words + 8:
            # Trim single overly long sentence cleanly at clause punctuation if available
            clauses = re.split(r"[;:]\s+", s)
            if len(clauses) > 1 and len(clauses[0].split()) >= 10:
                return clauses[0].rstrip(",;:") + "."
        chosen.append(s)
        words += sw
        if words >= target_words - 3:
            break
    return " ".join(chosen)


def build_storyboard(slug, fm, content):
    """Creates an engaging 6-scene (~60s) storyboard customized for YouTube Shorts."""
    title = fm.get("title", "Craft & Code")
    summary = fm.get("summary", "")
    category = fm.get("tags", "Sanat & Teknoloji")
    if isinstance(category, str) and category.startswith("["):
        category = category.strip("[]'\" ").split(",")[0].strip("'\" ")

    # Curated ~60-second (6-scene, ~94-100 source words -> ~56-60s) storylines
    storyboards = {
        "kintsugi-ve-dijital-kusur": [
            {
                "headline": "Kırığın Poetikası: Kintsugi",
                "caption": "Kusuru gizlemek yerine altınla parlatmak... Kırık bir ayıp değil, nesnenin en dürüst hafızasıdır.",
                "voice": "Kusuru gizlemek yerine altınla parlatmak... Kırılan nesne çöpe mi gider, yoksa en dürüst hafızasına mı dönüşür?",
                "image": "kintsugi-porselen-macro.jpg"
            },
            {
                "headline": "15. Yüzyıl Muromachi & Wabi-Sabi",
                "caption": "Şogun Ashikaga Yoshimasa'nın çay kâsesi, demir zımbalar yerine altın lake maki-e sanatıyla ölümsüzleşti.",
                "voice": "On beşinci yüzyılda Şogun Yoşimasa'nın çay kâsesi, metal zımba yerine Vabi Sabi estetiğiyle altınla birleştirildi.",
                "image": "kintsugi-glitch-cover.jpg"
            },
            {
                "headline": "Ki-Urushi ve Muro Simyası",
                "caption": "Urushi reçinesi kuru havada değil, %80 nemli dolaplarda enzimlerle sertleşir; ardından 24 ayar kinpun serpilir.",
                "voice": "Urushi reçinesi yüzde seksen nemli dolaplarda haftalarca sertleşir; ardından kırığa yirmi dört ayar altın tozu serpilir.",
                "image": "kintsugi-porselen-macro.jpg"
            },
            {
                "headline": "3D Ağlarda Açık Sınır Kodu",
                "caption": "3 boyutlu taramalarda tek üçgene ait kenarlar, kırığın topolojik haritasını milimetrik olarak ele verir.",
                "voice": "Üç boyutlu taramalarda algoritmalar ağdaki açık sınır kenarlarını bularak o yarığı altın poligon dikişiyle mühürler.",
                "image": "kintsugi-glitch-cover.jpg"
            },
            {
                "headline": "Glitch Art & Kentsel Kintsugi",
                "caption": "Rosa Menkman dosya hatalarını yüceltirken, Rachel Sussman kent asfaltındaki çatlakları altın reçineyle dolduruyor.",
                "voice": "Roza Menkman dijital kod hatalarını estetik kılarken, Reyçıl Sasman kent asfaltındaki yaraları altınla onarıyor.",
                "image": "kintsugi-porselen-macro.jpg"
            },
            {
                "headline": "Yaralarımızı Kodlamak",
                "caption": "Kusur nesnenin sonu değil, biricikliğinin başladığı yerdir. Araştırmanın tamamı Craft & Code'da.",
                "voice": "Kusuru silmeyen bu teknoloji ve zanaat diyaloğu Craft and Code'da. Takipte kalın.",
                "image": "kintsugi-glitch-cover.jpg",
                "cta": True
            }
        ],
        "dokuma-tezgahindan-koda": [
            {
                "headline": "Delikli Kartlardan Koda",
                "caption": "Bilgisayarın ilk somut dili silikonda değil; ahşap bir el dokuma tezgâhının ikili geriliminde doğdu.",
                "voice": "İlk bilgisayar kodu silikonda değil, taşradaki ahşap bir el dokuma tezgâhında yazıldı desek?",
                "image": "weaving-and-code-cover.jpg"
            },
            {
                "headline": "Çözgü, Atkı ve İkili Mantık",
                "caption": "Dikey her çözgü teli, yatay atkı sırasının ya üstündedir (1) ya altında (0); üçüncü durum yoktur.",
                "voice": "Dokuma saf bir ikili cebirdir. Her çözgü ipliği, mekik geçerken ya yukarı kalkar yani bir, ya sıfır olur.",
                "image": "weaving-and-code-cover.jpg"
            },
            {
                "headline": "Jacquard Tezgâhı & Ada Lovelace",
                "caption": "1804'te Jacquard delikli kartlarla dokumayı programladı; Ada Lovelace bu mantığı Analitik Motor'a taşıdı.",
                "voice": "Bin sekiz yüz dörtte Jakar delikli kartları buldu. Eyda Lavleys ise ilk algoritmayı bu tezgâhtan ilhamla kurdu.",
                "image": "weaving-and-code-cover.jpg"
            },
            {
                "headline": "Örgü Matris Cebiri ve Bauhaus",
                "caption": "Anni Albers'ın ızgaraları ve tahşiye-armür planı, bugünkü D = L x P x T ikili matris çarpımının ta kendisidir.",
                "voice": "Bezayağı, dimi ve saten örgüler matris cebriyle hesaplanır. Pikseller, dokuma ilmeklerinin doğrudan sayısal torunudur.",
                "image": "weaving-and-code-cover.jpg"
            },
            {
                "headline": "İşlemeli 8-Bit Bilgisayar",
                "caption": "Ebru Kurbak bakır iplikle 8-bit bilgisayar örerken, Phillip Stearns RAM çökmelerini yün halılara dokuyor.",
                "voice": "Ebru Kurbak iletken ipliklerle nakışlı bilgisayar örerken, Filip Störns bellek çökmelerini yüne dokuyor.",
                "image": "weaving-and-code-cover.jpg"
            },
            {
                "headline": "Kadim Zanaat & Sayısal Gelecek",
                "caption": "Geçmiş ile gelecek, aynı kumaşın çözgüsü ve atkısıdır. Araştırmanın tamamı Craft & Code'da.",
                "voice": "İplikten koda uzanan bu büyüleyici hikâye Craft and Code'da. Bizi takip edin.",
                "image": "weaving-and-code-cover.jpg",
                "cta": True
            }
        ],
        "selcuklu-cini-ve-3d-baski": [
            {
                "headline": "Parametrik Selçuklu Çinisi",
                "caption": "Batı'dan 500 yıl önce keşfedilen girih geometrisi, bugün robotik 3D kil baskısıyla yeniden doğuyor.",
                "voice": "Selçuklu ustalarının beş yüz yıl önce çözdüğü geometri, bugün robotik üç boyutlu kil yazıcılarla canlanıyor.",
                "image": "selcuklu-cini-cover.jpg"
            },
            {
                "headline": "Konya Karatay'dan Topkapı Tomarı'na",
                "caption": "1251 Karatay Medresesi kubbesi ve Topkapı Tomarı, tek kelime yazı olmadan kör pergel çizgileriyle kurulmuştu.",
                "voice": "Konya Karatay ustaları ölçüleri yazıyla değil, Topkapı Tomarı'ndaki kör pergel izleriyle aktarırdı.",
                "image": "selcuklu-cini-girih-mozaik.jpg"
            },
            {
                "headline": "Kesme Çini & Metal Oksit Simyası",
                "caption": "Bakır turkuazı ve kobalt levhalar elde yontulur; arka kenarları harca kilitlensin diye pahlanır.",
                "voice": "Kuvarslı hamur pişince turkuaz ve kobalt karolar elde yontulur; harca kilitlensin diye arkadan eğimli kesilir.",
                "image": "selcuklu-cini-girih-mozaik.jpg"
            },
            {
                "headline": "Yarı-Kristal Altın Oran Kodu",
                "caption": "2007'de Peter Lu, beş girih karosunun Penrose'dan yüzyıllar önce aperiyodik kristal kurduğunu kanıtladı.",
                "voice": "Fizikçi Piitır Lu, beş girih karosunun altın oranla bölünerek tekrarsız yarı kristal desen kurduğunu kanıtladı.",
                "image": "selcuklu-cini-robotik-kil.jpg"
            },
            {
                "headline": "Robotik Kil & Akıllı Cepheler",
                "caption": "Ronald Rael ve Studio RAP, robotik kil kollarıyla kadim çini modüllerini parametrik cephelere dönüştürüyor.",
                "voice": "Stüdyo Rap ve Ronald Rael, aynı özyinelemeli kodu kil yazıcılara verip yaşayan cepheler inşa ediyor.",
                "image": "selcuklu-cini-robotik-kil.jpg"
            },
            {
                "headline": "Kadim Mimari & Robotik",
                "caption": "Sınırlı kurallardan sonsuz mekân düzeni örme sanatı: tüm vaka ve kodlar Craft & Code'da.",
                "voice": "Selçuklu taşından robotik kile uzanan bu mimari serüven Craft and Code'da. Takipte kalın.",
                "image": "selcuklu-cini-cover.jpg",
                "cta": True
            }
        ],
        "ebru-ve-sivi-algoritmalar": [
            {
                "headline": "Sıvı Algoritmalar: Ebru",
                "caption": "Ebru, dünyanın ilk generatif sanatıdır. Usta fırçayı kâğıda değdirmez; akışkanın parametrelerini kurar.",
                "voice": "Ebru sanatı, dünyanın en eski generatif kodlama pratiği olabilir mi? Usta boyayı değil, suyu programlar.",
                "image": "ebru-cover.jpg"
            },
            {
                "headline": "Semerkand'dan Osmanlı Ekolüne",
                "caption": "1608 tarihli ilk risaleden Necmeddin Okyay'ın çiçekli ebrusuna kadar su yüzeyi kopyalanamaz şifreler üretti.",
                "voice": "Bin altı yüz sekizde yazılan risaleden Necmeddin Okyay'a kadar her ebru, kopyalanamaz tekil bir izdi.",
                "image": "ebru-tekne-vektor.jpg"
            },
            {
                "headline": "Kitre ve Sığır Ödünün Fiziği",
                "caption": "Kitre zamkı viskoz bir yatak kurarken, sığır ödü yüzey gerilimini kırarak boya halkalarını dengeler.",
                "voice": "Kitre suyu yoğunlaştırır. Sığır ödü ise yüzey gerilimini kırıp her boya damlasının çapını milimetrik ayarlar.",
                "image": "ebru-tekne-vektor.jpg"
            },
            {
                "headline": "Lu & Jaffer Akış Denklemleri",
                "caption": "Her yeni damla önceki halkaları alan koruyarak dışa iter; tarak çekimi ise eksponansiyel sürükleme yaratır.",
                "voice": "Akışkanlar matematiğinde her damla önceki halkaları dışa iter, tarak dişleri sıvıyı eksponansiyel kıvırır.",
                "image": "ebru-cover.jpg"
            },
            {
                "headline": "Veri Pigmentleri & Projeksiyon",
                "caption": "Garip Ay ebru teknesini projeksiyonla canlandırırken, Refik Anadol verileri dijital akışkanlara dönüştürüyor.",
                "voice": "Garip Ay tekneyi ışıkla sahneye taşırken, Refik Anadol verileri aynı akışkan kodlarla heykelleştiriyor.",
                "image": "ebru-tekne-vektor.jpg"
            },
            {
                "headline": "Doğanın Akışkan Kodu",
                "caption": "Ebru ve hesaplamalı akışkanlar dinamiği incelemesinin tamamı Craft & Code'da.",
                "voice": "Su üzerine nakış ile akışkan kodlarının buluşması Craft and Code'da. Bizi takip edin.",
                "image": "ebru-cover.jpg",
                "cta": True
            }
        ],
        "hat-sanati-ve-robotik-kaligrafi": [
            {
                "headline": "Kamış Kalemin Nefesi",
                "caption": "Hüsn-i hat, coşkulu bir el izinin ötesinde sıkı 'nokta' modülü ve kat açısı geometrisi barındırır.",
                "voice": "Özgür görünen klasik hat sanatı, aslında yüzyıllardır işlenen en sıkı geometrik oran sistemlerinden biridir.",
                "image": "hat-sanati-cover.jpg"
            },
            {
                "headline": "İbn Mukle ve Osmanlı Ekolü",
                "caption": "İbn Mukle'nin Aklâm-ı Sitte sistemi her harfi nokta birimine bağlarken, Şeyh Hamdullah ritmi zirveye taşıdı.",
                "voice": "İbn Mukle her harfi kalem ucunun eşkenar nokta birimiyle ölçtü. Osmanlı ustaları bu orana nefes kattı.",
                "image": "hat-sanati-kamis-nokta.jpg"
            },
            {
                "headline": "Kat Açısı, Lika ve Aharlı Kâğıt",
                "caption": "38 derecelik kat kesimi kalın-ince geçişi kurarken, mühreli aharlı kâğıt ve ham ipek lika akışı dengeler.",
                "voice": "Otuz sekiz derece kesilen kamış çizgiyi inceltip kalınlaştırır. Mühreli aharlı kâğıt ve ipek lika akışı korur.",
                "image": "hat-sanati-kamis-nokta.jpg"
            },
            {
                "headline": "Bézier Eğrileri ve METAFONT",
                "caption": "Donald Knuth, harf omurgasını kat açılı bir kalemin kübik eğri yörüngesi olarak dijital koda dönüştürdü.",
                "voice": "Donald Knuth dijital tipografide harfleri boyamak yerine, merkez omurgada gezen sanal bir kamış kalem kodladı.",
                "image": "hat-sanati-robotik-vektor.jpg"
            },
            {
                "headline": "Sougwen Chung & Robotik Düet",
                "caption": "Sougwen Chung'ın robot kolları fırça ivmesini öğrenirken, AxiDraw çiziciler hakiki is mürekkebiyle yazıyor.",
                "voice": "Sovgen Çang fırçayla çizerken, yapay zekâlı robot kollar onun el hafızasını okuyup kâğıtta karşılık veriyor.",
                "image": "hat-sanati-robotik-vektor.jpg"
            },
            {
                "headline": "Bedenin ve Kodun Hattı",
                "caption": "Kamış kalemden kübik Bézier eğrilerine uzanan tam dosya Craft & Code'da.",
                "voice": "Kadim harflerin ve robotik çizicilerin ortak geometrisi Craft and Code'da. Takipte kalın.",
                "image": "hat-sanati-cover.jpg",
                "cta": True
            }
        ],
        "kok-boyacilik-ve-biyo-tasarim": [
            {
                "headline": "Toprağın Moleküler Rengi",
                "caption": "Endüstriyel renk sabit bir hex kodudur; kök boyacılıkta ise renk kazan başında canlı bir kimyasal çıktıdır.",
                "voice": "Bugün renk ekranda sabit bir kod; oysa kadim boyahanelerde köklerle anbean hesaplanan canlı bir kimyaydı.",
                "image": "kok-boya-cover.jpg"
            },
            {
                "headline": "Türk Kırmızısı ve Lonca Sırları",
                "caption": "Rubia tinctorum köklerinden doğan Edirne Kırmızısı'nın 17 aşamalı tarifi devlet sırrı gibi korundu.",
                "voice": "Boyacı kökünden gelen Türk Kırmızısı öyle kalıcıydı ki, Avrupalı ustalar bu reçete için Anadolu'ya geldi.",
                "image": "kok-boya-geleneksel-kazan.jpg"
            },
            {
                "headline": "Mordan Şelatlama ve İndigo Küpü",
                "caption": "Aynı kök şapla kızıl, demirle mor olur; indigo ise havadaki oksijenle kırk saniyede laciverde döner.",
                "voice": "Şap alizarini kızıl yaparken, demir tuzu aynı kazanı morartır. İndigo ise havayla temas edince laciverde kilitlenir.",
                "image": "kok-boya-geleneksel-kazan.jpg"
            },
            {
                "headline": "Kazandan Bakteriyel Difüzyon Koduna",
                "caption": "Kazan pH eşiği ve daldırma doygunluğu, 2 boyutlu reaksiyon-difüzyon algoritmalarıyla birebir örtüşür.",
                "voice": "Metal iyonu ve pe haş dengesi, yazılımda saf bir veri dönüştürme hattı ve difüzyon ağı gibidir.",
                "image": "kok-boya-bakteriyel-algoritma.jpg"
            },
            {
                "headline": "Faber Futures & Akustik Bakteriler",
                "caption": "DOBAG Anadolu köklerini diriltirken, Natsai Audrey Chieza bakterileri pH ile programlayıp ipek boyuyor.",
                "voice": "Dobag projesi kök tariflerini kurtarırken, Natsai Odri Çieza bakterileri pe haşla yönetip susuz ipek boyuyor.",
                "image": "kok-boya-bakteriyel-algoritma.jpg"
            },
            {
                "headline": "Doğanın Zehirsiz Renk Kodu",
                "caption": "Boya kazanı kimyasından biyo-algoritmalara tüm analiz Craft & Code'da yayında.",
                "voice": "Rengi maddenin metabolizmasından çağıran bu hikâye Craft and Code'da. Bizi takip edin.",
                "image": "kok-boya-cover.jpg",
                "cta": True
            }
        ],
        "cam-ufleme-ve-isik-kirilmasi": [
            {
                "headline": "Ateşin Viskozitesi: Cam Zanaatı",
                "caption": "Cam ne katıdır ne sıvı; 1100°C ateşte yerçekimiyle yarışan amorf bir katıdır.",
                "voice": "Cam ne tam katıdır ne sıvı; bin yüz derece potada otuz saniyede katılaşan sıcak bir akışkandır.",
                "image": "cam-ufleme-cover.jpg"
            },
            {
                "headline": "Murano Adası'ndan Beykoz'a",
                "caption": "1291'de Murano'da doğan cristallo ve Beykoz Çeşm-i Bülbül sarmalları optik biliminin önünü açtı.",
                "voice": "Venedik cam fırınlarını Murano Adası'na kapattı; Angelo Barovier'in berrak kristali teleskopların önünü açtı.",
                "image": "cam-ufleme-murano-atolye.jpg"
            },
            {
                "headline": "Çelik Boru ve Buhar Yastığı",
                "caption": "Usta boruyu sürekli çevirir; ıslak armut ağacındaki buhar yastığı kor camı çizmeden merkezler.",
                "voice": "Usta boruyu hiç durmadan döndürür; ıslak armut ağacı kalıptaki buhar yastığı camı çizmeden kusursuz merkezler.",
                "image": "cam-ufleme-murano-atolye.jpg"
            },
            {
                "headline": "Snell Kırılması & GLSL Raymarching",
                "caption": "Cam fitillerinin kırdığı ışık ağları, GLSL shader'larda RGB kırılması ve kostik olarak kodlanır.",
                "voice": "Kaburgalı camın masaya düşürdüğü ışık ağları, reymarçing kodunda renk kanallarını kıran Snell yasasıyla çizilir.",
                "image": "cam-ufleme-caustics-raymarching.jpg"
            },
            {
                "headline": "Neri Oxman & 3D Şeffaf Cam Baskı",
                "caption": "Neri Oxman'ın G3DP yazıcısı 1165 derecelik erimiş camı G-Code yörüngeleriyle duvarlara örüyor.",
                "voice": "Em Ay Ti'da Neri Oksman erimiş camı kalıpsız biçimde üç boyutlu nozulla akıtıp ışık sütunları üretiyor.",
                "image": "cam-ufleme-caustics-raymarching.jpg"
            },
            {
                "headline": "Nefes, Ateş ve Vektör",
                "caption": "Fırının termodinamiğinden gerçek zamanlı ışık simülasyonuna tam dosya Craft & Code'da.",
                "voice": "Ateşin optik kuralları ile shader kodlarının buluşması Craft and Code'da. Takipte kalın.",
                "image": "cam-ufleme-cover.jpg",
                "cta": True
            }
        ],
        "kundekari-ve-parametrik-ahsap": [
            {
                "headline": "Çivisiz ve Tutkalsız Geometri",
                "caption": "Hakikî kündekâri tek bir çivi ya da tutkal olmadan ahşap parçaları 800 yıl ayakta tutar.",
                "voice": "Sekiz yüz yıl boyunca tek bir çivi ya da tutkal sürmeden sapasağlam kalan ahşabın sırrı nedir?",
                "image": "kundekari-ahsap-cover.jpg"
            },
            {
                "headline": "Konya Alâeddin ve Beyşehir Mirası",
                "caption": "1155 Konya Alâeddin ve 1299 Beyşehir Eşrefoğlu minberleri hakikî geçme ustalığının yaşayan anıtlarıdır.",
                "voice": "Bin yüz elli beş tarihli Konya Alaeddin ve Beyşehir minberleri, yüzlerce yıldız parçasıyla hâlâ dimdiktir.",
                "image": "kundekari-ve-parametrik-ahsap-ai-48712-1.jpg"
            },
            {
                "headline": "Dolgu, Kayıt ve Lamba Sırrı",
                "caption": "Oluklu kayıtlar, zıvanalı yıldız dolguların içinde mevsimsel genleşme payı bırakarak çatlamayı önler.",
                "voice": "Ahşap yazın şişer, kışın büzülür. Usta dolguları kayıt oluğunda iki milimetre boşlukla serbest bırakmıştır.",
                "image": "kundekari-ahsap-cover.jpg"
            },
            {
                "headline": "Higroskopik Tolerans Algoritması",
                "caption": "Kerestenin nem genleşme katsayısı, parametrik doğramacılıkta CNC lamba oluğu derinliğini otomatik hesaplar.",
                "voice": "Bu nefes payı bugün ahşap kodlarında higroskopik tolerans olarak hesaplanıp robotik frezeye aktarılıyor.",
                "image": "kundekari-ve-parametrik-ahsap-ai-48712-1.jpg"
            },
            {
                "headline": "ETH Zürih & 7 Eksenli Robotik",
                "caption": "Gramazio Kohler ve EPFL IBOIS, vidaya ihtiyaç duymadan geçme ahşap kubbeler ören robotlar geliştiriyor.",
                "voice": "E te ha Zürih araştırmacıları yedi eksenli robotlarla çivisiz kırlangıç eklemler oyup ahşap kabuklar kuruyor.",
                "image": "kundekari-ahsap-cover.jpg"
            },
            {
                "headline": "Nefes Alan Strüktürler",
                "caption": "Tutkalın hapsettiğini geometri özgürleştirir. Tüm analiz ve Python eklem kodu Craft & Code'da.",
                "voice": "Ahşabın hareketini koda katan bu kadim zanaat hikâyesi Craft and Code'da. Bizi takip edin.",
                "image": "kundekari-ve-parametrik-ahsap-ai-48712-1.jpg",
                "cta": True
            }
        ],
        "dovme-bakir-ve-akustik-rezonans": [
            {
                "headline": "Çekicin Yankısı: Dövme Bakır",
                "caption": "Kazancılar Çarşısı'nda bakıra inen her çekiç darbesi, hem formu kurar hem rezonans tınısını akort eder.",
                "voice": "Kazancılar Çarşısı'ndaki çekiç darbelerinin aslında bakırın ses frekansını akort eden bir perküsyon olduğunu biliyor muydunuz?",
                "image": "dovme-bakir-cover.jpg"
            },
            {
                "headline": "Anadolu Bakır Ocakları ve Perdah",
                "caption": "Gaziantep ve Kahramanmaraş çarşılarında ustalar, metali ateş ve sık halkalı perdah çekiçleriyle sertleştirir.",
                "voice": "Gaziantep ustaları bakırı yekpare levhadan yükseltir; sık vurulan perdah darbeleri kabı hem sertleştirir hem çanlaştırır.",
                "image": "dovme-bakir-ve-akustik-r-img-20221115-wa0011-506209-612d.jpg"
            },
            {
                "headline": "Tavlama Ateşi ve Kulakla Teşhis",
                "caption": "Soğuk dövmede bakırın sesi tizleşince 600°C ocağa girer; su verilince kristal kafesi yeniden yumuşar.",
                "voice": "Bakır soğuk dövmeden sertleşip tizleştiğinde altı yüz derecede tavlanıp suya girer; atomik kafes anında yumuşar.",
                "image": "dovme-bakir-ve-akustik-r-kalem-isciligi-baki-654894-6321.jpg"
            },
            {
                "headline": "Chladni Düğümleri ve Modal Sentez",
                "caption": "Her vuruş ince plaka özdeğerlerini uyarır; sertlik ve sönüm bilgisayar müziğinde Modal senteze dönüşür.",
                "voice": "Örs üstündeki bu sertlik değişimi ses mühendisliğinde Kladni düğümleri ve Modal sentezle birebir modellenir.",
                "image": "dovme-bakir-ve-akustik-r-images-532371-b663.jpg"
            },
            {
                "headline": "Harry Bertoia, IRCAM & Zimoun",
                "caption": "Bertoia bakır gonglarla Sonambient heykeller kurarken, IRCAM Modalys metal tınısını sıfırdan hesaplıyor.",
                "voice": "Heri Bertoya bakır çubuklarıyla hoparlörsüz ses ormanları kurarken, İrkam Modalis kristal özdeğerlerinden ses üretiyor.",
                "image": "dovme-bakir-ve-akustik-r-gaziantep-in-tarihi-582761-0cd9.jpg"
            },
            {
                "headline": "Kristal ve Sayının Rezonansı",
                "caption": "Çekiç poliritimlerinden algoritmik ses heykellerine tüm dosya Craft & Code'da yayında.",
                "voice": "Anadolu bakır ocağından ses laboratuvarlarına uzanan araştırmamız Craft and Code'da. Takipte kalın.",
                "image": "dovme-bakir-ve-akustik-r-gaziantep-in-tarihi-547117-d6d4.jpg",
                "cta": True
            }
        ],
        "telkari-ve-algoritmik-kafesler": [
            {
                "headline": "Gümüşün Özyinelemesi: Telkâri",
                "caption": "Mardin ve Midyat atölyelerinde iki ince gümüş tel burulup damla ve vav kıvrımlarına dönüştürülür.",
                "voice": "Mardin ve Midyat ustalarının saç teli inceliğinde gümüşten ördüğü kafesler bir büyüme algoritması olabilir mi?",
                "image": "telkari-ve-algoritmik-ka-mardin-telkari-1-139373-0da5.jpg"
            },
            {
                "headline": "Mezopotamya'dan Midyat Çarşısına",
                "caption": "Beş bin yıllık gümüş tel işçiliği, Süryani ve Anadolu ustalarının elinde kendi kendini taşıyan ağlara dönüştü.",
                "voice": "Beş bin yıllık Mezopotamya mirası, Midyat ustalarının elinde taşıyıcı çerçeveye gerek duymayan dantel strüktürlere evrildi.",
                "image": "telkari-ve-algoritmik-ka-mardin-telkari-2-204853-1b31.jpg"
            },
            {
                "headline": "Kıvrım Modülleri ve Kaynak Tozu",
                "caption": "İki burgulu kıl tel haddeden çekilir; damla, mekik ve vav birimleri kükürt ve toz kaynakla birleştirilir.",
                "voice": "Önce iki gümüş tel burularak örselenir; ardından vav ve damla kıvrımları ısı altında tek parçaya kaynatılır.",
                "image": "telkari-ve-algoritmik-ka-mardin-telkari-3-353673-c1b2.jpg"
            },
            {
                "headline": "Fraktal L-Sistem Büyüme Kodu",
                "caption": "Telkârinin temel kıvrım kuralları, doğadaki dallanmayı üreten Aristid Lindenmayer L-Sistem grameriyle birebir örtüşür.",
                "voice": "Aynı vav ve damla motifini küçülterek eklemek, yazılımda fraktal El Sistem büyüme kurallarının ta kendisidir.",
                "image": "telkari-ve-algoritmik-ka-mardin-telkari-1-139373-0da5.jpg"
            },
            {
                "headline": "Minimal Yüzey & Algoritmik Takı",
                "caption": "Nervous System ve Neri Oxman, hücresel ağları 3D metal baskıyla telkâri hafifliğine taşıyor.",
                "voice": "Günümüzde üretken tasarım stüdyoları bu hücresel kıvrımları üç boyutlu metal yazıcılarla yeni yapılara dönüştürüyor.",
                "image": "telkari-ve-algoritmik-ka-mardin-telkari-2-204853-1b31.jpg"
            },
            {
                "headline": "Gümüş Telden Fraktal Koda",
                "caption": "Midyat telkâri zanaatı ve özyinelemeli kafes geometrisi araştırması Craft & Code'da.",
                "voice": "İki ince gümüş telden fraktal koda uzanan bu inceleme Craft and Code'da. Takipte kalın.",
                "image": "telkari-ve-algoritmik-ka-mardin-telkari-3-353673-c1b2.jpg",
                "cta": True
            }
        ],
        "mukarnas-ve-parametrik-geometri": [
            {
                "headline": "Taşın Özyinelemeli Gökyüzü",
                "caption": "Düzlemsel bir şablonun katman katman yükselerek 3D kubbeye dönüştüğü Selçuklu mukarnas geometrisi.",
                "voice": "Selçuklu taş ustalarının iki boyutlu çizimden gökyüzüne yükselen katmanlı taş kubbeleri nasıl kurduğunu düşündünüz mü?",
                "image": "selcuklu-cini-cover.jpg"
            },
            {
                "headline": "Divriği'den Kâşî'nin Risalesine",
                "caption": "On beşinci yüzyılda Gıyaseddin el-Kâşî, mukarnas hücrelerinin izdüşüm hesabını matematiksel kural dizilerine yazdı.",
                "voice": "On beşinci yüzyılda matematikçi El Kâşî, mukarnas hücrelerinin her basamağını adım adım algoritmik formüllere döktü.",
                "image": "selcuklu-cini-girih-mozaik.jpg"
            },
            {
                "headline": "Tumar Planı ve Katman Hücreleri",
                "caption": "Usta şablon üzerinde yarım kubbecik, badem ve ayakları kat kat örerek ağırlığı taşıyan sarkıtlar oyar.",
                "voice": "Ustalar tumar adı verilen düzlem plandan okuyarak her katta farklı açılı taş bademleri ağırlık merkezine dizerdi.",
                "image": "selcuklu-cini-girih-mozaik.jpg"
            },
            {
                "headline": "İzdüşüm & Parametrik Kabuk Kodu",
                "caption": "2D mukarnas katman planı, parametrik algoritmalarda yüksekliği katman indeksiyle atanmış 3D kabuk çözücüsüdür.",
                "voice": "Yazılımda düzlem hücreleri yükselterek üç boyutlu kabuk çözmek, mukarnas tumarının doğrudan sayısal karşılığıdır.",
                "image": "selcuklu-cini-robotik-kil.jpg"
            },
            {
                "headline": "ETH Block Group & Topkapı Tomarı",
                "caption": "ETH Zürih Block Research Group, sıkıştırma altındaki kabuk taş yapıları bu kadim dengeyle hesaplıyor.",
                "voice": "E te ha Zürih araştırmacıları harçsız taş tonozları bugün tam da bu katmanlı denge çözücüleriyle tasarlıyor.",
                "image": "selcuklu-cini-robotik-kil.jpg"
            },
            {
                "headline": "Taşın Katmanlı Algoritması",
                "caption": "Selçuklu mukarnasları ve izdüşüm geometrisi araştırmasının tamamı Craft & Code'da.",
                "voice": "Kadim taş işçiliğinden parametrik mimariye uzanan bu dosya Craft and Code'da. Takipte kalın.",
                "image": "selcuklu-cini-cover.jpg",
                "cta": True
            }
        ],
        "sedefkarlik-ve-yapisal-renk-fotonigi": [
            {
                "headline": "Işığın Kakması: Sedefkârlık",
                "caption": "Sedefkârların ahşaba gömdüğü deniz kabuğu boyadan değil, nano katmanların ışığı kırmasından parlar.",
                "voice": "Sedef kakma bir ahşaba baktığınızda gördüğünüz gökkuşağı parıltısının boya değil, nano ölçekli ışık kırılması olduğunu biliyor muydunuz?",
                "image": "kundekari-ahsap-cover.jpg"
            },
            {
                "headline": "Sedefkâr Mehmed Ağa Geleneği",
                "caption": "Sultanahmet Camii'nin de mimarı Sedefkâr Mehmed Ağa, abanoz ve sedefi Osmanlı zirvesine taşımıştı.",
                "voice": "Osmanlı sanatında Sedefkâr Mehmed Ağa ekolü, abanoz ve ceviz yüzeylere deniz kabuklarını kıl payı boşluksuz işlerdi.",
                "image": "kundekari-ahsap-cover.jpg"
            },
            {
                "headline": "Aragonit Nano Tabakaları",
                "caption": "Deniz kabuğunun mikroskobik aragonit kristalleri, dalga boyu mertebesindeki katmanlarda ışığı seçerek yansıtır.",
                "voice": "İstiridye kabuğundaki aragonit plakaları görünür ışık dalga boyunda dizildiği için her açıda başka renk üretir.",
                "image": "kundekari-ahsap-cover.jpg"
            },
            {
                "headline": "İnce Film Girişimi & BRDF Shader",
                "caption": "Bilgisayar grafiklerinde yanardöner malzeme simülasyonu, bu nano kalınlıktaki film girişim denklemini çözer.",
                "voice": "Üç boyutlu grafik motorlarında ince film girişimi shader kodu, sedefteki fiziksel dalga boyu girişimini hesaplar.",
                "image": "cam-ufleme-caustics-raymarching.jpg"
            },
            {
                "headline": "Biyofotonik & Yapısal Renkler",
                "caption": "Modern fotonik laboratuvarları pigment kullanmadan asla solmayan nanokristal kaplamalar geliştiriyor.",
                "voice": "Bugün malzeme bilimciler deniz kabuğunu taklit ederek kimyasal boya kullanmadan solmayan yapısal renkler üretiyor.",
                "image": "cam-ufleme-caustics-raymarching.jpg"
            },
            {
                "headline": "Katmanlardaki Fiziksel Işık",
                "caption": "Osmanlı sedefkârlığından ince film shader kodlarına tüm araştırma Craft & Code'da.",
                "voice": "Karanlık cevizden nano fotoniğe uzanan bu ışık yolculuğu Craft and Code'da. Bizi takip edin.",
                "image": "kundekari-ahsap-cover.jpg",
                "cta": True
            }
        ],
        "litografiden-silikon-fotolitografiye": [
            {
                "headline": "Yağ ile Suyun Çip Devrimi",
                "caption": "1796'da Bavyera kireçtaşında doğan yağ-su litografisi, bugün işlemcileri basan fotolitografinin atasıdır.",
                "voice": "Cebimizdeki işlemcileri üreten fotolitografinin, iki yüz yıl önce bir taş baskı atölyesinde doğduğunu söylesek?",
                "image": "selcuklu-cini-cover.jpg"
            },
            {
                "headline": "Alois Senefelder'in 1796 Keşfi",
                "caption": "Senefelder kireçtaşına yağlı kalemle çizip yüzeyi ıslattığında yağ ve suyun birbirini ittiğini keşfetti.",
                "voice": "Bin yedi yüz doksan altıda Senefelder, gözenekli kireçtaşında yağlı boya ile suyun birbirini ittiğini fark etti.",
                "image": "hat-sanati-kamis-nokta.jpg"
            },
            {
                "headline": "Maske, Aside Yedirme & Baskı",
                "caption": "Geleneksel taş baskıda yağlı maske alanları korurken, su ve zayıf asit boş yüzeyleri mürekkebe kapatır.",
                "voice": "Taş yüzeydeki çizim yağ mürekkebini tutarken, arap zamklı ıslak taş kalan tüm alanı temiz saklar.",
                "image": "selcuklu-cini-girih-mozaik.jpg"
            },
            {
                "headline": "Taş Maskeden Silikon Fotoreziste",
                "caption": "Modern çip üretiminde taşın yerini silikon disk, yağlı kalemin yerini ise UV ışığa duyarlı fotorezist alır.",
                "voice": "Çip fabrikasında taşın yerini silikon plaka, kalemin yerini ışığa duyarlı maske ve kimyasal aşındırma alır.",
                "image": "selcuklu-cini-robotik-kil.jpg"
            },
            {
                "headline": "ASML EUV Nanometre Maskeleri",
                "caption": "Nanometre ölçeğinde trilyonlarca transistör hâlâ iki boyutlu maske projeksiyonu mantığıyla basılmaktadır.",
                "voice": "Bugün nanometre ölçekli çipler bile on sekizinci yüzyıl taş baskısındaki maske ve aşındırma prensibiyle çalışıyor.",
                "image": "selcuklu-cini-robotik-kil.jpg"
            },
            {
                "headline": "Kireçtaşından Silikon Çağına",
                "caption": "Taş baskıdan işlemci mimarisine uzanan araştırma yazısı Craft & Code'da yayında.",
                "voice": "Zanaat baskısından mikroçip devrimine uzanan bu inceleme Craft and Code'da. Takipte kalın.",
                "image": "selcuklu-cini-cover.jpg",
                "cta": True
            }
        ],
    }

    # Return matched curated ~60s storyboard
    if slug in storyboards:
        return category, storyboards[slug]

    # Intelligent 6-scene (~60s) fallback built from the actual article prose and visuals
    cover_img_file = _resolve_scene_image(fm.get("cover_image", "weaving-and-code-cover.jpg"))
    scene_imgs = [cover_img_file]
    for raw_src in re.findall(r'!\[[^\]]*\]\(([^)\s]+)', content or ""):
        cand = Path(raw_src.split("?")[0]).name
        if cand and cand not in scene_imgs:
            resolved = _resolve_scene_image(cand, fallback_cover="")
            if resolved == cand:
                scene_imgs.append(cand)

    sections = _extract_prose_chunks(content)
    intro_prose = ""
    body_sections = []
    for sec_title, sec_text in sections:
        if not sec_title:
            intro_prose = sec_text
        elif "kaynak" not in sec_title.lower() and "bibliyograf" not in sec_title.lower():
            body_sections.append((sec_title, sec_text))

    s2_h, s2_t = body_sections[0] if len(body_sections) >= 1 else ("Tarihsel Kökler", intro_prose)
    s3_h, s3_t = body_sections[1] if len(body_sections) >= 2 else ("Malzeme ve Atölye", summary)
    s4_h, s4_t = body_sections[2] if len(body_sections) >= 3 else ("Gelenekselden Koda", summary)
    s5_h, s5_t = body_sections[3] if len(body_sections) >= 4 else ("Çağdaş Sanat & Vaka", summary)
    s6_h, s6_t = body_sections[4] if len(body_sections) >= 5 else ("Eleştirel Sentez", summary)

    fallback_scenes = [
        {
            "headline": title.strip(),
            "caption": _complete_caption_text(summary or intro_prose),
            "voice": _pick_spoken_excerpt(f"{title}. {summary}", target_words=16),
            "image": scene_imgs[0 % len(scene_imgs)],
        },
        {
            "headline": s2_h,
            "caption": _complete_caption_text(s2_t),
            "voice": _pick_spoken_excerpt(s2_t, target_words=16) or "Geleneksel zanaatlar, insan bedeninin malzemeyle kurduğu en derin bilgi sistemleridir.",
            "image": scene_imgs[1 % len(scene_imgs)],
        },
        {
            "headline": s3_h,
            "caption": _complete_caption_text(s3_t),
            "voice": _pick_spoken_excerpt(s3_t, target_words=16) or "Her araç ve ham madde atölyede kendi fiziksel kurallarını yazılıma benzer bir disipline dönüştürür.",
            "image": scene_imgs[2 % len(scene_imgs)],
        },
        {
            "headline": s4_h,
            "caption": _complete_caption_text(s4_t),
            "voice": _pick_spoken_excerpt(s4_t, target_words=16) or "Kadim atölyedeki fiziksel oranlar bugün doğrudan algoritmik parametrelere ve koda çevriliyor.",
            "image": scene_imgs[3 % len(scene_imgs)],
        },
        {
            "headline": s5_h,
            "caption": _complete_caption_text(s5_t),
            "voice": _pick_spoken_excerpt(s5_t, target_words=16) or "Çağdaş sanatçılar bu kadim bilgiyi modern yapay zekâ ve robotik sistemlerle buluşturuyor.",
            "image": scene_imgs[4 % len(scene_imgs)],
        },
        {
            "headline": "Craft & Code Araştırmaları",
            "caption": _complete_caption_text(s6_t) or "Zanaat ve teknolojinin kesiştiği tüm araştırmalar için sitemizi ziyaret edin.",
            "voice": "Zanaat ve kodun kesişimindeki tüm araştırmalar Craft and Code'da. Bizi takip etmeyi unutmayın.",
            "image": scene_imgs[5 % len(scene_imgs)],
            "cta": True,
        }
    ]
    return category, fallback_scenes


RASTER_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def _resolve_scene_image(img_ref, fallback_cover="weaving-and-code-cover.jpg"):
    """Resolves a scene image reference to an existing raster filename in public/images."""
    raw = str(img_ref or "").split("?")[0].strip()
    name = Path(raw).name if raw else ""
    if name:
        pub_path = PUBLIC_DIR / "images" / name
        dist_path = DIST_DIR / "images" / name
        if not pub_path.exists() and dist_path.exists():
            pub_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dist_path, pub_path)
        if pub_path.exists() and pub_path.suffix.lower() in RASTER_EXTS:
            return name

    if fallback_cover:
        fb_name = Path(str(fallback_cover).split("?")[0].strip()).name
        fb_path = PUBLIC_DIR / "images" / fb_name
        if fb_name and fb_path.exists() and fb_path.suffix.lower() in RASTER_EXTS:
            return fb_name

    return "weaving-and-code-cover.jpg"


def _find_article_markdown(slug):
    md_file = CONTENT_DIR / "published" / "tr" / f"{slug}.md"
    if not md_file.exists():
        md_file = CONTENT_DIR / "drafts" / "tr" / f"{slug}.md"
    if not md_file.exists():
        matches = list(CONTENT_DIR.glob(f"**/{slug}.md"))
        if matches:
            md_file = matches[0]
        else:
            raise FileNotFoundError(f"Article not found for slug: {slug}")
    return md_file


def _collect_article_images(slug, fm):
    raw_candidates = []
    if fm.get("cover_image"):
        raw_candidates.append(fm.get("cover_image"))
    for md in sorted(CONTENT_DIR.glob(f"**/{slug}.md")):
        txt = md.read_text(encoding="utf-8")
        m_cov = re.search(r'^cover_image:\s*["\']?([^"\'\n]+)', txt, re.M)
        if m_cov:
            raw_candidates.append(m_cov.group(1).strip())
        for raw_src in re.findall(r'!\[[^\]]*\]\(([^)\s]+)', txt):
            raw_candidates.append(raw_src)

    seen = set()
    images = []
    for cand in raw_candidates:
        fn = Path(str(cand or "").split("?")[0].strip()).name
        if not fn or fn in seen:
            continue
        pub_path = PUBLIC_DIR / "images" / fn
        if pub_path.exists() and pub_path.suffix.lower() in RASTER_EXTS:
            seen.add(fn)
            images.append({
                "url": f"/images/{fn}",
                "filename": fn,
                "name": Path(fn).stem.replace("-", " ").replace("_", " ").title(),
            })
    return images


def _normalize_scene(scene, idx, total_count, fallback_cover):
    headline = str(scene.get("headline") or "").strip() or f"Sahne {idx + 1}"
    caption = str(scene.get("caption") or "").strip()
    voice = str(scene.get("voice") or "").strip() or caption or headline
    clean_img = _resolve_scene_image(scene.get("image") or scene.get("image_url"), fallback_cover=fallback_cover)
    return {
        "headline": headline,
        "caption": caption,
        "voice": voice,
        "image": clean_img,
        "image_url": f"/images/{clean_img}",
        "cta": bool(scene.get("cta", idx == total_count - 1 and total_count > 1)),
    }


def get_shorts_storyboard(slug, force_reset=False):
    """Returns saved or default storyboard scenes, article images, and existing Shorts meta."""
    md_file = _find_article_markdown(slug)
    fm, content = parse_article_markdown(md_file)
    default_category, default_scenes = build_storyboard(slug, fm, content)
    fallback_cover = fm.get("cover_image", "weaving-and-code-cover.jpg")

    saved_path = STORYBOARDS_DIR / f"{slug}.json"
    saved_voice_id = DEFAULT_VOICE_ID
    if not force_reset and saved_path.exists():
        try:
            saved = json.loads(saved_path.read_text(encoding="utf-8"))
            category = str(saved.get("category") or "").strip() or default_category
            raw_scenes = _heal_truncated_scenes(saved.get("scenes") or default_scenes, default_scenes)
            if saved.get("voice_id") in VOICE_PRESETS:
                saved_voice_id = saved["voice_id"]
        except Exception:
            category = default_category
            raw_scenes = default_scenes
    else:
        category = default_category
        raw_scenes = default_scenes

    scenes = [
        _normalize_scene(sc, idx, len(raw_scenes), fallback_cover)
        for idx, sc in enumerate(raw_scenes)
    ]

    meta_path = VIDEOS_DIR / f"{slug}-shorts-meta.json"
    video_path = VIDEOS_DIR / f"{slug}-shorts.mp4"
    existing_meta = None
    if meta_path.exists() and video_path.exists():
        try:
            existing_meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if not force_reset and existing_meta.get("voice_id") in VOICE_PRESETS and not saved_path.exists():
                saved_voice_id = existing_meta["voice_id"]
        except Exception:
            existing_meta = None

    clean_title = fm.get("title", slug)
    default_yt_title = format_youtube_shorts_title(clean_title)
    default_yt_desc = (
        f"{clean_title}\n\n"
        f"{fm.get('summary', '')}\n\n"
        f"📖 Araştırmanın tamamını okumak ve küratöryel arşivi incelemek için: https://rkiritoglu.github.io/Craft-Code/yazi/{slug}.html\n\n"
        f"#Shorts #CraftAndCode #SanatTarihi #GeneratifSanat #Teknoloji #KreatifKodlama"
    )

    return {
        "slug": slug,
        "title": clean_title,
        "category": category,
        "voice_id": saved_voice_id,
        "voice_presets": list_voice_presets(),
        "scenes": scenes,
        "article_images": _collect_article_images(slug, fm),
        "meta": existing_meta,
        "default_youtube_title": default_yt_title,
        "default_youtube_description": default_yt_desc,
    }


def save_shorts_storyboard(slug, category, scenes, voice_id=None):
    """Validates and persists a custom Shorts storyboard and voice preset for an article slug."""
    if not isinstance(scenes, list) or not (1 <= len(scenes) <= 10):
        raise ValueError("Shorts kurgusu 1 ile 10 arasında sahne içermelidir.")

    md_file = _find_article_markdown(slug)
    fm, _ = parse_article_markdown(md_file)
    fallback_cover = fm.get("cover_image", "weaving-and-code-cover.jpg")

    clean_category = str(category or "").strip() or "Sanat & Teknoloji"
    clean_voice_id = get_voice_preset(voice_id)["id"]
    cleaned_scenes = []
    for idx, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        cleaned_scenes.append(_normalize_scene(sc, idx, len(scenes), fallback_cover))

    if not cleaned_scenes:
        raise ValueError("Geçerli sahne verisi bulunamadı.")

    STORYBOARDS_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "slug": slug,
        "category": clean_category,
        "voice_id": clean_voice_id,
        "scenes": cleaned_scenes,
    }
    (STORYBOARDS_DIR / f"{slug}.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return {"category": clean_category, "voice_id": clean_voice_id, "scenes": cleaned_scenes}


def render_shorts_video(
    slug,
    output_file=None,
    custom_storyboard=None,
    custom_category=None,
    custom_youtube_title=None,
    custom_youtube_description=None,
    custom_voice_id=None,
):
    """Main rendering engine for a single YouTube Shorts video."""
    print(f"\n🎬 Starting YouTube Shorts generation for: {slug}...")

    md_file = _find_article_markdown(slug)
    fm, content = parse_article_markdown(md_file)
    default_category, default_scenes = build_storyboard(slug, fm, content)
    fallback_cover = fm.get("cover_image", "weaving-and-code-cover.jpg")

    active_voice_id = get_voice_preset(custom_voice_id)["id"] if custom_voice_id else DEFAULT_VOICE_ID

    if custom_storyboard:
        saved = save_shorts_storyboard(
            slug,
            custom_category or default_category,
            custom_storyboard,
            voice_id=active_voice_id,
        )
        category = saved["category"]
        active_voice_id = saved["voice_id"]
        storyboard = saved["scenes"]
    else:
        saved_path = STORYBOARDS_DIR / f"{slug}.json"
        if saved_path.exists():
            try:
                saved = json.loads(saved_path.read_text(encoding="utf-8"))
                category = str(custom_category or saved.get("category") or default_category).strip()
                if not custom_voice_id and saved.get("voice_id") in VOICE_PRESETS:
                    active_voice_id = saved["voice_id"]
                raw_scenes = _heal_truncated_scenes(saved.get("scenes") or default_scenes, default_scenes)
                storyboard = [
                    _normalize_scene(sc, idx, len(raw_scenes), fallback_cover)
                    for idx, sc in enumerate(raw_scenes)
                ]
            except Exception:
                category = str(custom_category or default_category).strip()
                storyboard = [
                    _normalize_scene(sc, idx, len(default_scenes), fallback_cover)
                    for idx, sc in enumerate(default_scenes)
                ]
        else:
            category = str(custom_category or default_category).strip()
            storyboard = [
                _normalize_scene(sc, idx, len(default_scenes), fallback_cover)
                for idx, sc in enumerate(default_scenes)
            ]

    active_voice_preset = get_voice_preset(active_voice_id)
    total_scenes = len(storyboard)

    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    if not output_file:
        output_file = VIDEOS_DIR / f"{slug}-shorts.mp4"
    else:
        output_file = Path(output_file)

    temp_dir = Path(tempfile.mkdtemp(prefix="craft_shorts_"))

    try:
        scene_assets = []
        speech_durations = []
        scene_durations = []

        # Pass 1: Synthesize narration for all scenes and align each scene duration strictly to its speech
        for idx, scene in enumerate(storyboard):
            scene_num = idx + 1
            print(f"  • Synthesizing & prepping Scene {scene_num}/{total_scenes}: {scene['headline']}...")

            # 1. Audio Narration
            speech_wav = temp_dir / f"speech_{scene_num}.wav"
            voice_text = str(scene.get("voice") or scene.get("caption") or scene.get("headline") or "Craft and Code").strip()
            synthesize_speech(voice_text, speech_wav, voice_id=active_voice_id)
            audio_dur = get_audio_duration(speech_wav)
            raw_scene_dur = max(MIN_SCENE_DURATION, SCENE_LEAD_IN_SEC + audio_dur + SCENE_TAIL_PAD_SEC)
            total_frames = max(int(round(MIN_SCENE_DURATION * FPS)), math.ceil(raw_scene_dur * FPS))
            scene_dur = round(total_frames / FPS, 2)
            speech_durations.append(round(audio_dur, 2))
            scene_durations.append(scene_dur)
            print(f"    ⏱️ Scene {scene_num}: speech={audio_dur:.2f}s -> scene={scene_dur:.2f}s")

            # 2. Base Cropped Image
            img_filename = _resolve_scene_image(scene.get("image") or scene.get("image_url"), fallback_cover=fallback_cover)
            img_path = PUBLIC_DIR / "images" / img_filename

            base_canvas = create_base_canvas(img_path)
            base_frame_path = temp_dir / f"base_{scene_num}.jpg"
            base_canvas.save(base_frame_path, quality=95)

            # Save thumbnail from Scene 1
            if scene_num == 1:
                thumb_path = VIDEOS_DIR / f"{slug}-shorts-thumb.jpg"
                base_canvas.save(thumb_path, quality=90)
                if DIST_DIR.exists():
                    (DIST_DIR / "videos").mkdir(parents=True, exist_ok=True)
                    shutil.copy2(thumb_path, DIST_DIR / "videos" / f"{slug}-shorts-thumb.jpg")

            # 3. Transparent Typographic Overlay
            overlay = render_scene_overlay(
                scene_num=scene_num,
                total_scenes=total_scenes,
                category=category,
                headline=scene["headline"],
                quote_text=scene["caption"],
                cta_mode=scene.get("cta", False)
            )
            overlay_path = temp_dir / f"overlay_{scene_num}.png"
            overlay.save(overlay_path, "PNG")

            scene_assets.append({
                "scene_num": scene_num,
                "speech_wav": speech_wav,
                "base_frame_path": base_frame_path,
                "overlay_path": overlay_path,
            })

        total_speech_duration = round(sum(speech_durations), 2)
        total_duration = round(sum(scene_durations), 2)
        print(f"  ⏱️ Synced {total_scenes} scenes -> total={total_duration:.2f}s (speech={total_speech_duration:.2f}s)")

        scene_video_clips = []
        lead_in_ms = int(round(SCENE_LEAD_IN_SEC * 1000))

        # Pass 2: Render each scene clip locked to its narration duration with calibrated Ken Burns motion
        for asset, scene_duration in zip(scene_assets, scene_durations):
            scene_num = asset["scene_num"]
            scene_clip = temp_dir / f"clip_{scene_num}.mp4"
            total_frames = max(1, int(round(scene_duration * FPS)))
            z_step = round(0.14 / total_frames, 6)

            # Alternating zoom direction (zoom in on odd, zoom out on even) smoothly over full scene
            if scene_num % 2 == 1:
                zoom_expr = f"zoompan=z='min(zoom+{z_step},1.15)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={FPS}"
            else:
                zoom_expr = f"zoompan=z='max(1.15-{z_step}*on,1.0)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={FPS}"

            render_cmd = [
                "ffmpeg", "-y",
                "-loop", "1", "-i", str(asset["base_frame_path"]),
                "-loop", "1", "-i", str(asset["overlay_path"]),
                "-i", str(asset["speech_wav"]),
                "-filter_complex",
                f"[0:v]{zoom_expr},format=yuv420p[bg];"
                f"[bg][1:v]overlay=0:0:shortest=1[vout];"
                f"[2:a]adelay={lead_in_ms}:all=1,apad[aout]",
                "-map", "[vout]",
                "-map", "[aout]",
                "-c:v", "libopenh264",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "192k",
                "-t", str(scene_duration),
                str(scene_clip)
            ]
            subprocess.run(render_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            scene_video_clips.append(scene_clip)

        # 5. Concatenate Scenes with Concat Demuxer
        print("  • Assembling and mixing ambient soundtrack...")
        concat_txt = temp_dir / "concat_list.txt"
        with open(concat_txt, "w") as f:
            for clip in scene_video_clips:
                f.write(f"file '{clip.resolve()}'\n")

        raw_concat_video = temp_dir / "raw_concat.mp4"
        cmd_concat = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_txt),
            "-c", "copy",
            str(raw_concat_video)
        ]
        subprocess.run(cmd_concat, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # 6. Generate Master Ambient Track matching total duration
        ambient_wav = temp_dir / "master_ambient.wav"
        generate_ambient_track(total_duration, ambient_wav)

        # 7. Final Audio Mix (Ducking narration over ambient music) + FastStart MP4
        cmd_final = [
            "ffmpeg", "-y",
            "-i", str(raw_concat_video),
            "-i", str(ambient_wav),
            "-filter_complex",
            "[0:a]volume=1.4[voice];"
            "[1:a]volume=0.28[music];"
            "[voice][music]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-movflags", "+faststart",
            str(output_file)
        ]
        subprocess.run(cmd_final, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # Measure actual muxed output duration accurately
        measured_duration = get_audio_duration(output_file)
        if measured_duration > 1.0:
            total_duration = measured_duration

        # Copy to dist for instant web serving
        if DIST_DIR.exists():
            (DIST_DIR / "videos").mkdir(parents=True, exist_ok=True)
            shutil.copy2(output_file, DIST_DIR / "videos" / output_file.name)

        # 8. Create YouTube SEO Metadata Package
        clean_title = fm.get("title", slug)
        yt_title = str(custom_youtube_title or "").strip() or format_youtube_shorts_title(clean_title)
        yt_desc = str(custom_youtube_description or "").strip() or (
            f"{clean_title}\n\n"
            f"{fm.get('summary', '')}\n\n"
            f"📖 Araştırmanın tamamını okumak ve küratöryel arşivi incelemek için: https://rkiritoglu.github.io/Craft-Code/yazi/{slug}.html\n\n"
            f"#Shorts #CraftAndCode #SanatTarihi #GeneratifSanat #Teknoloji #KreatifKodlama"
        )
        seo_meta = {
            "slug": slug,
            "category": category,
            "voice_id": active_voice_id,
            "voice_label": active_voice_preset["label"],
            "storyboard": storyboard,
            "scene_timings": [
                {"scene": idx + 1, "speech_sec": sd, "scene_sec": sc_d}
                for idx, (sd, sc_d) in enumerate(zip(speech_durations, scene_durations))
            ],
            "youtube_title": yt_title,
            "youtube_description": yt_desc,
            "hashtags": [
                "#Shorts", "#CraftAndCode", "#GeneratifSanat",
                "#SanatTarihi", "#Teknoloji", "#GelenekselZanaat"
            ],
            "duration": round(total_duration, 1),
            "resolution": "1080x1920 (9:16)",
            "video_url": f"/videos/{output_file.name}",
            "thumb_url": f"/videos/{slug}-shorts-thumb.jpg",
            "file_size_kb": round(output_file.stat().st_size / 1024, 1)
        }

        meta_json_path = VIDEOS_DIR / f"{slug}-shorts-meta.json"
        meta_json_path.write_text(json.dumps(seo_meta, indent=2, ensure_ascii=False), encoding="utf-8")
        if DIST_DIR.exists():
            shutil.copy2(meta_json_path, DIST_DIR / "videos" / meta_json_path.name)

        print(f"✨ YouTube Shorts ready: {output_file} ({seo_meta['duration']}s, {seo_meta['file_size_kb']} KB)")
        return seo_meta

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

def generate_daily_shorts():
    """Finds the most recent published article and generates a YouTube Shorts video for it."""
    pub_dir = CONTENT_DIR / "published" / "tr"
    if not pub_dir.exists() or not list(pub_dir.glob("*.md")):
        pub_dir = CONTENT_DIR / "drafts" / "tr"
        
    articles = list(pub_dir.glob("*.md"))
    if not articles:
        print("❌ No articles found to generate Shorts!")
        return None
        
    articles.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    latest_slug = articles[0].stem
    return render_shorts_video(latest_slug)

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--all":
        pub_dir = CONTENT_DIR / "published" / "tr"
        for md in pub_dir.glob("*.md"):
            render_shorts_video(md.stem)
    elif len(sys.argv) > 1 and sys.argv[1] != "--latest":
        render_shorts_video(sys.argv[1])
    else:
        generate_daily_shorts()
