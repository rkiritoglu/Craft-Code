#!/usr/bin/env python3
"""
Craft&Code Visual Engine
Supports easy local image upload (base64 data URL -> public/images + dist/images),
topic-aware AI diffusion generation (optional API keys + Pollinations Flux),
and deterministic algorithmic atelier artwork fallback when offline.
"""

import base64
import hashlib
import io
import json
import math
import os
import random
import re
import shutil
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageOps

ROOT_DIR = Path(__file__).resolve().parent
CONTENT_DIR = ROOT_DIR / "content"
PUBLIC_DIR = ROOT_DIR / "public"
IMAGES_DIR = PUBLIC_DIR / "images"
DIST_IMAGES_DIR = ROOT_DIR / "dist" / "images"

MAX_UPLOAD_BYTES = 25 * 1024 * 1024

GENERIC_STEMS = {
    "", "image", "img", "paste", "pasted", "screenshot",
    "ekran-goruntusu", "unnamed", "blob", "photo", "file", "resim",
}

TURKISH_CRAFT_HINTS = {
    "dokuma": "handloom woven wool textile warp and weft threads",
    "tezgah": "traditional wooden weaving loom workshop",
    "ebru": "ottoman turkish paper marbling swirling pigments on water",
    "kintsugi": "japanese kintsugi porcelain repaired with molten gold seams",
    "cini": "seljuk geometric turquoise and cobalt ceramic tilework",
    "girih": "islamic geometric tessellation polygonal star mosaic",
    "hat": "traditional islamic reed pen calligraphy ink on burnished paper",
    "cam": "venetian murano molten glassblowing workshop light refraction",
    "kok": "botanical natural wool dyeing copper cauldron madder indigo",
    "boya": "natural mineral pigments and botanical dyes in artisan studio",
    "kundekari": "anatolian seljuk walnut wood interlocking geometric joinery",
    "ahsap": "carved aged walnut timber craft workshop",
    "bakir": "hand-hammered copper bowl dimpled texture anvil workshop",
    "dovme": "coppersmithing hammer planishing shimmering metal surface",
    "telkari": "delicate silver filigree twisted wire geometric jewelry",
    "mukarnas": "carved limestone seljuk muqarnas honeycomb dome geometry",
    "origami": "precision folded architectural paper geometric tessellation",
    "sedef": "iridescent mother-of-pearl inlay on dark ebony wood",
    "cilt": "ornate gold-tooled ottoman leather bookbinding",
    "litografi": "limestone lithography printing stone and ink rollers",
    "kece": "handmade anatolian felted wool organic fiber texture",
    "igne": "intricate three-dimensional silk needle lace botanical craft",
    "revzen": "ottoman carved gypsum and stained glass window light rays",
    "urushi": "deep glossy japanese urushi lacquerware with gold dust",
    "lutiye": "traditional wooden oud and violin luthier spruce soundboard",
    "comlek": "terracotta clay spinning on wooden potter wheel hands",
    "kagit": "handmade deckle-edge paper sheets drying on wooden screens",
    "hali": "hand-knotted anatolian wool carpet geometric motifs",
    "sam": "watered damascus wootz steel undulating blade pattern",
    "sepet": "triaxial woven bamboo and reed curved basket geometry",
    "minyatur": "ottoman miniature illuminated painting isometric architecture",
    "usturlap": "engraved antique brass astrolabe celestial projection rings",
}

CURATORIAL_ANGLES = [
    "tactile artisan workshop macro lighting, shallow depth of field, rich material texture",
    "craft-to-computational geometry visual bridge, glowing fine algorithmic vector overlays",
    "museum installation atmospheric perspective, warm chiaroscuro studio illumination",
    "structural schematic composition, architectural symmetry, high-contrast studio light",
]


def _slugify_name(name: str) -> str:
    tr_map = str.maketrans({
        "ç": "c", "Ç": "c",
        "ğ": "g", "Ğ": "g",
        "ı": "i", "İ": "i", "I": "i",
        "ö": "o", "Ö": "o",
        "ş": "s", "Ş": "s",
        "ü": "u", "Ü": "u",
        "â": "a", "Â": "a",
        "î": "i", "Î": "i",
        "û": "u", "Û": "u",
    })
    cleaned = str(name or "").translate(tr_map).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")
    return (cleaned[:48].strip("-")) or "image"


def _pretty_name(filename: str) -> str:
    stem = Path(filename).stem
    return stem.replace("-", " ").replace("_", " ").strip().title() or "Image"


def _mirror_to_dist(img_path: Path) -> None:
    if not img_path.exists():
        return
    DIST_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(img_path, DIST_IMAGES_DIR / img_path.name)


def _read_dotenv() -> dict:
    env_vars = {}
    env_file = ROOT_DIR / ".env"
    if not env_file.exists():
        return env_vars
    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            env_vars[k.strip()] = v.strip().strip('"').strip("'")
    except Exception:
        pass
    return env_vars


def _get_secret(key: str) -> str:
    val = os.environ.get(key, "").strip()
    if val:
        return val
    return _read_dotenv().get(key, "").strip()


def save_uploaded_image(filename: str, data_url: str, slug: str = "") -> dict:
    """Validates and saves a base64 data-URL image into public/images and mirrors to dist/images."""
    if not isinstance(data_url, str) or not data_url.strip():
        raise ValueError("Görsel verisi boş.")

    match = re.match(r"^data:([^;]+);base64,(.+)$", data_url.strip(), re.DOTALL)
    if not match:
        raise ValueError("Geçersiz görsel formatı (base64 data URL bekleniyor).")

    mime = match.group(1).strip().lower()
    b64_payload = re.sub(r"\s+", "", match.group(2))

    # Quick pre-check before decoding
    if len(b64_payload) > int(MAX_UPLOAD_BYTES * 1.4):
        raise ValueError("Görsel boyutu 25 MB sınırını aşıyor.")

    try:
        raw_bytes = base64.b64decode(b64_payload, validate=True)
    except Exception as exc:
        raise ValueError(f"Base64 çözme hatası: {exc}") from exc

    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("Görsel boyutu 25 MB sınırını aşıyor.")
    if len(raw_bytes) < 16:
        raise ValueError("Görsel dosyası geçersiz veya çok küçük.")

    orig_path = Path(filename or "image.png")
    orig_ext = orig_path.suffix.lower()
    raw_stem = _slugify_name(orig_path.stem)
    slug_prefix = _slugify_name(slug) if slug else ""

    if raw_stem in GENERIC_STEMS and slug_prefix:
        base_stem = f"{slug_prefix}-{raw_stem or 'image'}"
    elif slug_prefix and not raw_stem.startswith(slug_prefix[:12]):
        base_stem = f"{slug_prefix[:24]}-{raw_stem[:22]}"
    else:
        base_stem = raw_stem

    unique_suffix = f"{int(time.time() * 1000) % 1000000:06d}-{uuid.uuid4().hex[:4]}"
    stem = f"{base_stem[:44].strip('-')}-{unique_suffix}"

    IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    # SVG handling
    if orig_ext == ".svg" or mime == "image/svg+xml":
        try:
            svg_text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("SVG dosyası UTF-8 kodlamasında olmalıdır.") from exc
        lower_svg = svg_text.lower()
        if "<svg" not in lower_svg:
            raise ValueError("Geçerli bir SVG dosyası değil.")
        if "<script" in lower_svg:
            raise ValueError("Güvenlik nedeniyle <script> içeren SVG dosyaları yüklenemez.")

        out_name = f"{stem}.svg"
        out_path = IMAGES_DIR / out_name
        out_path.write_text(svg_text, encoding="utf-8")
        _mirror_to_dist(out_path)
        return {
            "url": f"/images/{out_name}",
            "filename": out_name,
            "name": _pretty_name(out_name),
            "is_raster": False,
        }

    # Raster handling
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img)
    except Exception as exc:
        raise ValueError(f"Desteklenmeyen veya bozuk görsel dosyası: {exc}") from exc

    if max(img.size) > 2400:
        img.thumbnail((2400, 2400), Image.Resampling.LANCZOS)

    has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    if has_alpha and (orig_ext in (".png", ".webp") or mime in ("image/png", "image/webp")):
        if orig_ext == ".webp" or mime == "image/webp":
            out_ext = ".webp"
            fmt = "WEBP"
            save_kwargs = {"quality": 92}
        else:
            out_ext = ".png"
            fmt = "PNG"
            save_kwargs = {"optimize": True}
        out_img = img.convert("RGBA")
    else:
        out_ext = ".jpg"
        fmt = "JPEG"
        save_kwargs = {"quality": 92, "optimize": True}
        if has_alpha:
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[3])
            out_img = bg
        else:
            out_img = img.convert("RGB")

    out_name = f"{stem}{out_ext}"
    out_path = IMAGES_DIR / out_name
    out_img.save(out_path, format=fmt, **save_kwargs)
    _mirror_to_dist(out_path)

    return {
        "url": f"/images/{out_name}",
        "filename": out_name,
        "name": _pretty_name(out_name),
        "is_raster": True,
    }


def _parse_frontmatter(md_path: Path) -> dict:
    if not md_path.exists():
        return {}
    text = md_path.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    if not m:
        return {}
    fm = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            val = v.strip().strip('"').strip("'")
            if val.startswith("[") and val.endswith("]"):
                val = [x.strip().strip('"').strip("'") for x in val[1:-1].split(",") if x.strip()]
            fm[k.strip()] = val
    return fm


def _load_article_context(slug: str) -> dict:
    ctx = {"title": "", "title_en": "", "subtitle": "", "tags": []}
    if not slug:
        return ctx

    for sub in ("published", "drafts"):
        tr_md = CONTENT_DIR / sub / "tr" / f"{slug}.md"
        en_md = CONTENT_DIR / sub / "en" / f"{slug}.md"
        if tr_md.exists():
            fm = _parse_frontmatter(tr_md)
            ctx["title"] = fm.get("title", "")
            ctx["subtitle"] = fm.get("subtitle", "") or fm.get("summary", "")
            ctx["tags"] = fm.get("tags", []) if isinstance(fm.get("tags"), list) else []
            if en_md.exists():
                fm_en = _parse_frontmatter(en_md)
                ctx["title_en"] = fm_en.get("title", "")
            break

    if not ctx["title"] or not ctx["title_en"]:
        try:
            from content_generator import MASTER_TOPIC_CATALOG
            for item in MASTER_TOPIC_CATALOG:
                if item.get("slug") == slug or item.get("id") == slug:
                    ctx["title"] = ctx["title"] or item.get("title", "")
                    ctx["title_en"] = ctx["title_en"] or item.get("title_en", "")
                    ctx["subtitle"] = ctx["subtitle"] or item.get("thesis_en", item.get("thesis", ""))
                    break
        except Exception:
            pass

    return ctx


def _translate_craft_hints(text: str) -> list[str]:
    lower = str(text or "").lower()
    tr_fold = str.maketrans({
        "ç": "c", "ğ": "g", "ı": "i", "İ": "i", "ö": "o", "ş": "s", "ü": "u",
        "â": "a", "î": "i", "û": "u",
    })
    folded = lower.translate(tr_fold)
    hints = []
    for key, hint in TURKISH_CRAFT_HINTS.items():
        if key in folded and hint not in hints:
            hints.append(hint)
    return hints[:3]


def _build_diffusion_prompts(slug: str, user_prompt: str, count: int) -> list[str]:
    ctx = _load_article_context(slug)
    combined_source = " ".join([
        slug.replace("-", " "),
        ctx.get("title", ""),
        ctx.get("title_en", ""),
        " ".join(ctx.get("tags", [])),
        user_prompt or "",
    ])
    craft_hints = _translate_craft_hints(combined_source)

    core_subject_parts = []
    if user_prompt and user_prompt.strip():
        core_subject_parts.append(user_prompt.strip())
    if ctx.get("title_en"):
        core_subject_parts.append(ctx["title_en"])
    elif ctx.get("title"):
        core_subject_parts.append(ctx["title"])
    elif slug:
        core_subject_parts.append(slug.replace("-", " "))
    if craft_hints:
        core_subject_parts.append(", ".join(craft_hints))

    subject = "; ".join([p for p in core_subject_parts if p]) or "traditional artisan craft meets computational geometry"

    prompts = []
    for idx in range(count):
        angle = CURATORIAL_ANGLES[idx % len(CURATORIAL_ANGLES)]
        prompts.append(
            f"{subject}, {angle}, dark bronze and amber gallery tones, no text, no watermark, museum editorial photography"
        )
    return prompts


def _try_openai_image(prompt: str, width: int, height: int) -> bytes | None:
    api_key = _get_secret("OPENAI_API_KEY")
    if not api_key:
        return None
    size = "1024x1792" if height > width else ("1024x1024" if width == height else "1792x1024")
    payload = json.dumps({
        "model": "dall-e-3",
        "prompt": prompt,
        "n": 1,
        "size": size,
        "response_format": "b64_json",
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.openai.com/v1/images/generations",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        item = (data.get("data") or [{}])[0]
        if item.get("b64_json"):
            return base64.b64decode(item["b64_json"])
        if item.get("url"):
            with urllib.request.urlopen(item["url"], timeout=30) as img_resp:
                return img_resp.read()
    except Exception:
        return None
    return None


def _try_gemini_image(prompt: str, width: int, height: int) -> bytes | None:
    api_key = _get_secret("GEMINI_API_KEY")
    if not api_key:
        return None
    aspect_ratio = "9:16" if height > width else ("1:1" if width == height else "16:9")
    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"imagen-3.0-generate-002:predict?key={urllib.parse.quote(api_key)}"
    )
    payload = json.dumps({
        "instances": [{"prompt": prompt}],
        "parameters": {"sampleCount": 1, "aspectRatio": aspect_ratio},
    }).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        preds = data.get("predictions") or []
        if preds and preds[0].get("bytesBase64Encoded"):
            return base64.b64decode(preds[0]["bytesBase64Encoded"])
    except Exception:
        return None
    return None


def _try_pollinations_image(prompt: str, width: int, height: int, seed: int) -> bytes | None:
    encoded_prompt = urllib.parse.quote(prompt, safe="")
    url = (
        f"https://image.pollinations.ai/prompt/{encoded_prompt}"
        f"?width={width}&height={height}&seed={seed}&nologo=true&model=flux"
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) CraftAndCodeStudio/2.0"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
        if len(raw) < 2048:
            return None
        return raw
    except Exception:
        return None


def _validate_and_fit_raster(raw_bytes: bytes, width: int, height: int) -> Image.Image | None:
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img.load()
        if img.width < 256 or img.height < 256:
            return None
        return ImageOps.fit(img.convert("RGB"), (width, height), method=Image.Resampling.LANCZOS)
    except Exception:
        return None


def _render_procedural_atelier_image(prompt: str, width: int, height: int, idx: int) -> Image.Image:
    """
    Generates a bespoke, gallery-grade algorithmic craft & geometry artwork offline.
    No text is rendered so it serves cleanly both inline and behind Shorts typography.
    """
    seed_bytes = hashlib.sha256(f"{prompt}|{idx}|{time.time_ns()}".encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(seed_bytes[:8], "big"))

    palettes = [
        # Terracotta & Gold Atelier
        [(18, 17, 16), (34, 27, 23), (178, 86, 52), (242, 178, 76), (38, 114, 134), (240, 230, 214)],
        # Cobalt Seljuk & Copper
        [(14, 16, 22), (22, 30, 44), (42, 146, 176), (226, 142, 68), (245, 200, 118), (235, 240, 244)],
        # Indigo Ebru & Amber
        [(15, 14, 19), (28, 25, 36), (112, 74, 148), (232, 152, 54), (56, 168, 160), (244, 236, 224)],
        # Walnut Kündekari & Brass
        [(17, 15, 13), (36, 28, 21), (154, 96, 52), (218, 172, 82), (82, 132, 118), (238, 226, 206)],
    ]
    pal = palettes[(seed_bytes[8] + idx) % len(palettes)]
    bg_dark, bg_mid, accent_a, accent_b, accent_c, ivory = pal

    canvas = Image.new("RGBA", (width, height), bg_dark + (255,))
    cx = int(width * rng.uniform(0.38, 0.62))
    cy = int(height * rng.uniform(0.38, 0.58))
    max_dim = max(width, height)

    # 1. Atmospheric gradient glow layers
    glow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow_layer)
    for step in range(18, 0, -1):
        ratio = step / 18.0
        rx = int(max_dim * 0.55 * ratio)
        ry = int(max_dim * 0.45 * ratio)
        col = bg_mid if step > 9 else accent_a
        alpha = int((1.0 - ratio) * 42 + 8)
        gdraw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=col + (alpha,))

    # Secondary complementary glow
    cx2 = width - cx
    cy2 = int(height * rng.uniform(0.25, 0.75))
    for step in range(10, 0, -1):
        ratio = step / 10.0
        r2 = int(max_dim * 0.34 * ratio)
        alpha = int((1.0 - ratio) * 28 + 4)
        gdraw.ellipse([cx2 - r2, cy2 - r2, cx2 + r2, cy2 + r2], fill=accent_c + (alpha,))

    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=max(24, width // 36)))
    canvas = Image.alpha_composite(canvas, glow_layer)

    # 2. Architectural warp-weft grid matrix (subtle computational syntax)
    grid_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    grid_draw = ImageDraw.Draw(grid_layer)
    spacing = max(36, min(width, height) // 18)
    for x in range(spacing // 2, width, spacing):
        alpha = 26 if (x // spacing) % 4 == 0 else 11
        grid_draw.line([(x, 0), (x, height)], fill=ivory + (alpha,), width=1)
    for y in range(spacing // 2, height, spacing):
        alpha = 26 if (y // spacing) % 4 == 0 else 11
        grid_draw.line([(0, y), (width, y)], fill=ivory + (alpha,), width=1)
    canvas = Image.alpha_composite(canvas, grid_layer)

    # 3. Concentric marbling / harmonic interference rings + Seljuk radial star geometry
    art_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    adraw = ImageDraw.Draw(art_layer)

    arms = rng.choice([8, 10, 12, 16])
    ring_count = 22
    base_rad = min(width, height) * 0.46
    phase = rng.uniform(0, math.tau)
    freq_m = rng.randint(3, 7)

    for r_idx in range(1, ring_count + 1):
        t = r_idx / ring_count
        radius = base_rad * t
        pts = []
        steps = 220
        for s in range(steps + 1):
            theta = (math.tau * s) / steps
            wobble = (
                0.08 * math.sin(arms * theta + phase + t * 2.5)
                + 0.045 * math.cos(freq_m * theta - t * 4.0)
            )
            rr = radius * (1.0 + wobble)
            px = cx + rr * math.cos(theta)
            py = cy + rr * math.sin(theta)
            pts.append((px, py))

        if r_idx % 3 == 0:
            col = accent_b + (int(165 - t * 65),)
            w_line = 2
        elif r_idx % 2 == 0:
            col = accent_c + (int(130 - t * 45),)
            w_line = 2
        else:
            col = accent_a + (int(115 - t * 40),)
            w_line = 1
        adraw.line(pts, fill=col, width=w_line)

    # Radial Seljuk girih / star chords
    chord_rad = min(width, height) * 0.42
    for k in range(arms * 2):
        theta = (math.tau * k) / (arms * 2) + phase * 0.25
        x1 = cx + chord_rad * 0.14 * math.cos(theta)
        y1 = cy + chord_rad * 0.14 * math.sin(theta)
        x2 = cx + chord_rad * 1.15 * math.cos(theta)
        y2 = cy + chord_rad * 1.15 * math.sin(theta)
        adraw.line([(x1, y1), (x2, y2)], fill=ivory + (38,), width=1)

    # Polygonal star web
    for poly_r_ratio, offset_step, color_rgba in [
        (0.22, 3, accent_b + (185,)),
        (0.34, 5, ivory + (135,)),
        (0.45, 7, accent_c + (155,)),
    ]:
        pr = min(width, height) * poly_r_ratio
        vertices = [
            (
                cx + pr * math.cos(math.tau * k / arms + phase * 0.25),
                cy + pr * math.sin(math.tau * k / arms + phase * 0.25),
            )
            for k in range(arms)
        ]
        for k in range(arms):
            p1 = vertices[k]
            p2 = vertices[(k + offset_step) % arms]
            adraw.line([p1, p2], fill=color_rgba, width=2)

    # 4. Golden kintsugi / Lissajous flowing filaments
    for f_idx in range(5):
        fx_amp = width * rng.uniform(0.28, 0.44)
        fy_amp = height * rng.uniform(0.26, 0.42)
        f_a = rng.randint(2, 5)
        f_b = rng.randint(3, 6)
        f_delta = rng.uniform(0.2, 2.8)
        f_pts = []
        for s in range(360):
            u = (math.tau * s) / 360.0
            px = width * 0.5 + fx_amp * math.sin(f_a * u + f_delta)
            py = height * 0.5 + fy_amp * math.sin(f_b * u)
            f_pts.append((px, py))
        f_col = (accent_b if f_idx % 2 == 0 else accent_c) + (110,)
        adraw.line(f_pts, fill=f_col, width=2)

    # Highlight luminous nodes at star intersections
    for k in range(arms):
        theta = math.tau * k / arms + phase * 0.25
        nr = min(width, height) * 0.34
        nx = cx + nr * math.cos(theta)
        ny = cy + nr * math.sin(theta)
        adraw.ellipse([nx - 4, ny - 4, nx + 4, ny + 4], fill=accent_b + (225,))

    soft_art = art_layer.filter(ImageFilter.GaussianBlur(radius=3))
    canvas = Image.alpha_composite(canvas, soft_art)
    canvas = Image.alpha_composite(canvas, art_layer)

    # 5. Subtle museum vignette & tactile grain
    rgb = canvas.convert("RGB")
    px_map = rgb.load()
    # Fast lightweight grain on sparse sample or draw micro-specks
    speck_draw = ImageDraw.Draw(rgb)
    for _ in range((width * height) // 180):
        sx = rng.randrange(0, width)
        sy = rng.randrange(0, height)
        r0, g0, b0 = px_map[sx, sy]
        d = rng.randint(-12, 14)
        speck_draw.point(
            (sx, sy),
            fill=(max(0, min(255, r0 + d)), max(0, min(255, g0 + d)), max(0, min(255, b0 + d))),
        )

    return rgb


def generate_topic_images(slug: str = "", user_prompt: str = "", count: int = 2, aspect: str = "16:10") -> list[dict]:
    """
    Generates 1..4 high-resolution images tailored to the article topic and user prompt.
    Tries configured AI APIs -> Pollinations Flux -> offline algorithmic atelier artwork fallback.
    """
    count = max(1, min(4, int(count or 2)))
    aspect_map = {
        "9:16": (1080, 1920),
        "1:1": (1024, 1024),
        "16:10": (1280, 800),
    }
    width, height = aspect_map.get(str(aspect or "16:10"), (1280, 800))
    prompts = _build_diffusion_prompts(slug, user_prompt, count)

    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    base_slug = _slugify_name(slug or user_prompt or "craft-code-ai")[:32]
    results = []

    for idx, prompt in enumerate(prompts):
        seed = (int(time.time() * 1000) + idx * 7919) % 99999999
        fitted_img = None
        engine = "procedural-atelier"

        for candidate_engine, fn in (
            ("openai-dalle3", lambda p=prompt: _try_openai_image(p, width, height)),
            ("gemini-imagen", lambda p=prompt: _try_gemini_image(p, width, height)),
            ("ai-diffusion", lambda p=prompt, s=seed: _try_pollinations_image(p, width, height, s)),
        ):
            raw_bytes = fn()
            if raw_bytes:
                fitted = _validate_and_fit_raster(raw_bytes, width, height)
                if fitted is not None:
                    fitted_img = fitted
                    engine = candidate_engine
                    break

        if fitted_img is None:
            fitted_img = _render_procedural_atelier_image(prompt, width, height, idx)
            engine = "procedural-atelier"

        out_name = f"{base_slug}-ai-{seed % 100000:05d}-{idx + 1}.jpg"
        out_path = IMAGES_DIR / out_name
        fitted_img.save(out_path, format="JPEG", quality=92, optimize=True)
        _mirror_to_dist(out_path)

        results.append({
            "url": f"/images/{out_name}",
            "filename": out_name,
            "name": _pretty_name(out_name),
            "engine": engine,
            "is_raster": True,
        })

    return results
