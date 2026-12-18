#!/usr/bin/env python3
"""
Craft&Code Interactive Server & Studio API
Supports in-browser live editing, dynamic gallery, live preview, topic generation, and YouTube Shorts creation.
"""

import argparse
from datetime import datetime
import http.server
import socketserver
import os
import signal
import sys
import time
import json
import re
import shutil
import subprocess
import threading
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from build import BASE_PATH, build_site, html_to_markdown
from content_generator import dismiss_proposal, generate_topic_draft, refresh_proposals
from image_generator import generate_topic_images, save_uploaded_image
from shorts_generator import (
    get_shorts_storyboard,
    list_voice_presets,
    render_shorts_video,
    save_shorts_storyboard,
    synthesize_voice_preview,
)

ROOT_DIR = Path(__file__).resolve().parent
DIST_DIR = ROOT_DIR / "dist"
CONTENT_DIR = ROOT_DIR / "content"
PUBLIC_DIR = ROOT_DIR / "public"
IMAGES_DIR = PUBLIC_DIR / "images"
VIDEOS_DIR = PUBLIC_DIR / "videos"
STUDIO_API_VERSION = 4
SERVE_FILE_MTIME = int(Path(__file__).resolve().stat().st_mtime)

class CraftCodeHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST_DIR), **kwargs)

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate')
        super().end_headers()

    def _send_json(self, status_code, payload):
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.end_headers()
        self.wfile.write(json.dumps(payload, ensure_ascii=False).encode('utf-8'))

    def _read_json_body(self):
        content_len = int(self.headers.get('Content-Length', 0))
        if content_len <= 0:
            return {}
        raw = self.rfile.read(content_len).decode('utf-8')
        return json.loads(raw) if raw.strip() else {}

    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        route = parsed_url.path
        qs = urllib.parse.parse_qs(parsed_url.query)

        if route in ['/tr', '/tr/', '/en', '/en/']:
            self.path = '/index.html'
            super().do_GET()
            return

        if route == '/api/health':
            self._send_json(200, {
                "ok": True,
                "app": "craft-and-code",
                "api_version": STUDIO_API_VERSION,
                "serve_mtime": SERVE_FILE_MTIME,
                "pid": os.getpid(),
            })
            return

        # Dynamic Gallery API: Returns ALL images in public/images
        if route == '/api/images/list':
            try:
                images = []
                if IMAGES_DIR.exists():
                    for f in sorted(IMAGES_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
                        if f.suffix.lower() in ['.jpg', '.jpeg', '.png', '.webp', '.svg']:
                            name = f.stem.replace("-", " ").replace("_", " ").title()
                            images.append({
                                "url": f"/images/{f.name}",
                                "name": name,
                                "filename": f.name,
                                "is_raster": f.suffix.lower() != '.svg'
                            })

                self._send_json(200, images)
                return
            except Exception as e:
                self._send_json(500, {"error": str(e)})
                return

        # List all generated Shorts videos
        if route == '/api/studio/list-shorts':
            try:
                shorts_list = []
                v_dir = PUBLIC_DIR / "videos"
                if v_dir.exists():
                    for f in v_dir.glob("*-meta.json"):
                        try:
                            meta = json.loads(f.read_text(encoding="utf-8"))
                            shorts_list.append(meta)
                        except Exception:
                            pass
                shorts_list.sort(key=lambda x: x.get("slug", ""))
                self._send_json(200, shorts_list)
                return
            except Exception as e:
                self._send_json(500, {"error": str(e)})
                return

        # Get Shorts storyboard & article images for interactive preview/editing
        if route == '/api/studio/shorts-storyboard':
            try:
                slug = (qs.get("slug") or [""])[0].strip()
                if not slug:
                    raise ValueError("Slug parametresi eksik.")
                reset = (qs.get("reset") or ["0"])[0] == "1"
                storyboard_data = get_shorts_storyboard(slug, force_reset=reset)
                self._send_json(200, {"ok": True, **storyboard_data})
                return
            except Exception as e:
                self._send_json(500, {"ok": False, "error": str(e)})
                return

        # Git sync status for one-click GitHub Pages update
        if route == '/api/studio/git-status':
            try:
                self._send_json(200, {"ok": True, **get_git_sync_status()})
                return
            except Exception as e:
                self._send_json(500, {"ok": False, "error": _scrub_git_secrets(str(e))})
                return

        super().do_GET()

    def do_POST(self):
        # 1. Studio: Approve & Generate Topic
        if self.path == '/api/studio/generate-topic':
            try:
                content_len = int(self.headers.get('Content-Length', 0))
                data = json.loads(self.rfile.read(content_len).decode('utf-8'))
                topic_key = data.get('topic_key')

                slug = generate_topic_draft(topic_key)
                build_site(include_drafts=True)

                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True, "slug": slug, "url": f"/yazi/{slug}.html"}).encode('utf-8'))
                print(f"  🎉 Generated topic draft: {slug}")
                return
            except Exception as e:
                print(f"  ❌ Error generating topic: {e}")
                self.send_response(500)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"ok": False, "error": str(e)}).encode('utf-8'))
                return

        # 2. Studio: Refresh Topics with Editorial Memory (No Duplicates)
        if self.path == '/api/studio/refresh-proposals':
            try:
                result = refresh_proposals(return_meta=True)
                build_site(include_drafts=True)

                payload = {"ok": True, **result}
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(json.dumps(payload, ensure_ascii=False).encode('utf-8'))
                print(f"  🔄 Refreshed topic proposals: {result.get('count', 0)} active ({result.get('total_available', 0)} available).")
                return
            except Exception as e:
                print(f"  ❌ Error refreshing topics: {e}")
                self.send_response(500)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False).encode('utf-8'))
                return

        # 2b. Studio: Persist Dismissed Topic Proposal
        if self.path == '/api/studio/dismiss-proposal':
            try:
                content_len = int(self.headers.get('Content-Length', 0))
                raw_body = self.rfile.read(content_len).decode('utf-8') if content_len > 0 else "{}"
                data = json.loads(raw_body)
                topic_id = data.get('topic_id') if isinstance(data, dict) else None
                if not isinstance(topic_id, str) or not topic_id.strip():
                    raise ValueError("Geçerli bir topic_id gönderilmedi.")

                dismiss_proposal(topic_id.strip())
                build_site(include_drafts=True)

                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True, "topic_id": topic_id.strip()}, ensure_ascii=False).encode('utf-8'))
                print(f"  🗑️ Dismissed topic proposal: {topic_id.strip()}")
                return
            except Exception as e:
                print(f"  ❌ Error dismissing topic proposal: {e}")
                self.send_response(500)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False).encode('utf-8'))
                return

        # 3. Studio: Delete Topic / Article
        if self.path == '/api/studio/delete':
            try:
                content_len = int(self.headers.get('Content-Length', 0))
                data = json.loads(self.rfile.read(content_len).decode('utf-8'))
                slug = data.get('slug')

                matches = list(CONTENT_DIR.glob(f"**/{slug}.md"))
                for m in matches:
                    if m.exists():
                        m.unlink()
                        print(f"  🗑️ Deleted file: {m.relative_to(CONTENT_DIR)}")

                build_site(include_drafts=True)

                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True}).encode('utf-8'))
                print(f"  🗑️ Deleted article: {slug}")
                return
            except Exception as e:
                print(f"  ❌ Error deleting article: {e}")
                self.send_response(500)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"ok": False, "error": str(e)}).encode('utf-8'))
                return

        # 4. Studio: Publish Article
        if self.path == '/api/studio/publish':
            try:
                content_len = int(self.headers.get('Content-Length', 0))
                data = json.loads(self.rfile.read(content_len).decode('utf-8'))
                slug = data.get('slug')

                matches = list(CONTENT_DIR.glob(f"**/{slug}.md"))
                pub_dir = CONTENT_DIR / "published"
                pub_dir.mkdir(parents=True, exist_ok=True)

                for m in matches:
                    text = m.read_text(encoding="utf-8")
                    text = re.sub(r'draft:\s*true', 'draft: false', text)

                    lang = "tr"
                    if "en" in m.parts:
                        lang = "en"

                    target_dir = pub_dir / lang
                    target_dir.mkdir(parents=True, exist_ok=True)
                    target_file = target_dir / m.name
                    target_file.write_text(text, encoding="utf-8")

                    if "drafts" in m.parts and m.exists():
                        m.unlink()
                        print(f"  📦 Moved to published: {target_file.relative_to(CONTENT_DIR)}")

                # Update memory
                mem_file = ROOT_DIR / "data" / "editorial_memory.json"
                if mem_file.exists():
                    try:
                        mem = json.loads(mem_file.read_text(encoding="utf-8"))
                        if slug not in mem.get("covered_slugs", []):
                            mem.setdefault("covered_slugs", []).append(slug)
                            mem_file.write_text(json.dumps(mem, indent=2, ensure_ascii=False), encoding="utf-8")
                    except Exception as me:
                        print(f"Memory update notice: {me}")

                build_site(include_drafts=True)

                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True}).encode('utf-8'))
                print(f"  🚀 Published article: {slug}")
                return
            except Exception as e:
                print(f"  ❌ Error publishing article: {e}")
                self.send_response(500)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"ok": False, "error": str(e)}).encode('utf-8'))
                return

        # 4b. Studio: Unpublish / Revert to Draft
        if self.path == '/api/studio/unpublish':
            try:
                content_len = int(self.headers.get('Content-Length', 0))
                data = json.loads(self.rfile.read(content_len).decode('utf-8'))
                slug = data.get('slug')

                matches = list(CONTENT_DIR.glob(f"**/{slug}.md"))
                drafts_dir = CONTENT_DIR / "drafts"
                drafts_dir.mkdir(parents=True, exist_ok=True)

                for m in matches:
                    text = m.read_text(encoding="utf-8")
                    text = re.sub(r'draft:\s*false', 'draft: true', text)

                    lang = "tr"
                    if "en" in m.parts:
                        lang = "en"

                    target_dir = drafts_dir / lang
                    target_dir.mkdir(parents=True, exist_ok=True)
                    target_file = target_dir / m.name
                    target_file.write_text(text, encoding="utf-8")

                    if "published" in m.parts and m.exists():
                        m.unlink()
                        print(f"  ↩️ Reverted to drafts: {target_file.relative_to(CONTENT_DIR)}")

                build_site(include_drafts=True)

                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True}).encode('utf-8'))
                print(f"  ↩️ Reverted article to draft: {slug}")
                return
            except Exception as e:
                print(f"  ❌ Error unpublishing article: {e}")
                self.send_response(500)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"ok": False, "error": str(e)}).encode('utf-8'))
                return

        # 4c. Studio: Save Shorts Storyboard (Without Rendering Video Yet)
        if self.path == '/api/studio/save-shorts-storyboard':
            try:
                data = self._read_json_body()
                slug = (data.get('slug') or '').strip()
                if not slug:
                    raise ValueError("Slug parameter missing")
                category = data.get('category', '')
                scenes = data.get('scenes')
                voice_id = data.get('voice_id')
                saved = save_shorts_storyboard(slug, category, scenes, voice_id=voice_id)
                self._send_json(200, {"ok": True, **saved})
                print(f"  🎞️ Saved Shorts storyboard: {slug} ({len(saved['scenes'])} scenes, voice={saved.get('voice_id')})")
                return
            except Exception as e:
                print(f"  ❌ Error saving Shorts storyboard: {e}")
                self._send_json(500, {"ok": False, "error": str(e)})
                return

        # 4c-bis. Studio: Live Voice Preset Preview (MP3 audio bytes in memory)
        if self.path == '/api/studio/preview-voice':
            try:
                data = self._read_json_body()
                voice_id = data.get('voice_id')
                sample_text = data.get('text', '')
                audio_bytes = synthesize_voice_preview(voice_id=voice_id, sample_text=sample_text)
                self.send_response(200)
                self.send_header('Content-Type', 'audio/mpeg')
                self.send_header('Content-Length', str(len(audio_bytes)))
                self.end_headers()
                self.wfile.write(audio_bytes)
                return
            except Exception as e:
                print(f"  ❌ Error previewing voice: {e}")
                self._send_json(500, {"ok": False, "error": str(e)})
                return

        # 4d. Studio: Generate YouTube Shorts Video (Supports Custom Storyboard, Voice & SEO)
        if self.path == '/api/studio/generate-shorts':
            try:
                data = self._read_json_body()
                slug = (data.get('slug') or '').strip()
                if not slug:
                    raise ValueError("Slug parameter missing")

                meta = render_shorts_video(
                    slug,
                    custom_storyboard=data.get('storyboard'),
                    custom_category=data.get('category'),
                    custom_youtube_title=data.get('youtube_title'),
                    custom_youtube_description=data.get('youtube_description'),
                    custom_voice_id=data.get('voice_id'),
                )
                build_site(include_drafts=True)

                self._send_json(200, {"ok": True, "meta": meta})
                print(f"  🎬 Generated YouTube Shorts video: {slug}")
                return
            except Exception as e:
                print(f"  ❌ Error generating Shorts: {e}")
                self._send_json(500, {"ok": False, "error": str(e)})
                return

        # 4e. Image Upload from Computer (Base64 Data URL -> public/images + dist/images)
        if self.path == '/api/images/upload':
            try:
                data = self._read_json_body()
                filename = data.get('filename', 'image.png')
                data_url = data.get('data_url', '')
                slug = data.get('slug', '')
                img_info = save_uploaded_image(filename, data_url, slug=slug)
                self._send_json(200, {"ok": True, "image": img_info})
                print(f"  📤 Uploaded image: {img_info['filename']}")
                return
            except Exception as e:
                print(f"  ❌ Error uploading image: {e}")
                self._send_json(500, {"ok": False, "error": str(e)})
                return

        # 4f. Topic-Aware AI Image Generation (+ Offline Procedural Fallback)
        if self.path == '/api/studio/generate-images':
            try:
                data = self._read_json_body()
                slug = data.get('slug', '')
                prompt = data.get('prompt', '')
                count = int(data.get('count', 2) or 2)
                aspect = data.get('aspect', '16:10')
                images = generate_topic_images(slug=slug, user_prompt=prompt, count=count, aspect=aspect)
                self._send_json(200, {"ok": True, "images": images})
                print(f"  ✨ Generated {len(images)} topic images for '{slug or 'custom'}'")
                return
            except Exception as e:
                print(f"  ❌ Error generating images: {e}")
                self._send_json(500, {"ok": False, "error": str(e)})
                return

        # 5. In-Browser Editor: Save Draft Edits (Frontmatter + Inline Body HTML -> Markdown)
        if self.path == '/api/save-draft':
            try:
                data = self._read_json_body()

                slug = data.get('slug')
                cover_image = str(data.get('cover_image') or '').strip()
                if BASE_PATH and cover_image.startswith(f"{BASE_PATH}/"):
                    cover_image = cover_image[len(BASE_PATH):]
                if cover_image.startswith("/images/") and "?" in cover_image:
                    cover_image = cover_image.split("?", 1)[0]

                tr_data = data.get('tr', {})
                en_data = data.get('en', {})

                tr_body_md = None
                if isinstance(tr_data.get("html"), str) and tr_data["html"].strip():
                    converted = html_to_markdown(tr_data["html"])
                    if converted.strip():
                        tr_body_md = converted

                en_body_md = None
                if isinstance(en_data.get("html"), str) and en_data["html"].strip():
                    converted = html_to_markdown(en_data["html"])
                    if converted.strip():
                        en_body_md = converted

                matches = list(CONTENT_DIR.glob(f"**/{slug}.md"))
                for m in matches:
                    if "/tr/" in str(m):
                        update_markdown_file(m, {
                            "title": tr_data.get("title"),
                            "subtitle": tr_data.get("subtitle"),
                            "cover_image": cover_image or None,
                            "cover_caption": tr_data.get("caption"),
                            "cover_credit": tr_data.get("credit")
                        }, new_body=tr_body_md)
                    elif "/en/" in str(m):
                        update_markdown_file(m, {
                            "title": en_data.get("title"),
                            "subtitle": en_data.get("subtitle"),
                            "cover_image": cover_image or None,
                            "cover_caption": en_data.get("caption"),
                            "cover_credit": en_data.get("credit")
                        }, new_body=en_body_md)

                build_site(include_drafts=True)

                self._send_json(200, {"ok": True})
                print(f"  💾 Saved draft edits: {slug}")
                return
            except Exception as e:
                print(f"  ❌ Error saving draft: {e}")
                self._send_json(500, {"ok": False, "error": str(e)})
                return

        # 6. Studio: One-click Git commit & push to GitHub Pages
        if self.path == '/api/studio/sync-github':
            try:
                data = self._read_json_body()
                msg = data.get('message', '') if isinstance(data, dict) else ''
                res = sync_repo_to_github(commit_message=msg)
                self._send_json(200, {"ok": True, **res})
                print(f"  ☁️ GitHub sync completed: pushed={res.get('pushed')}")
                return
            except Exception as e:
                err_safe = _scrub_git_secrets(str(e))
                print(f"  ❌ Error syncing to GitHub: {err_safe}")
                self._send_json(500, {"ok": False, "error": err_safe})
                return

        self.send_error(404, "Endpoint not found")


def _scrub_git_secrets(text):
    cleaned = re.sub(r"(https?://[^:/@\s]+):[^@\s]+@", r"\1:***@", str(text or ""))
    cleaned = re.sub(r"\b(?:ghp|github_pat)_[A-Za-z0-9_]+\b", "***", cleaned)
    return cleaned


def _run_git(args, cwd=ROOT_DIR, timeout=45):
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )


def get_git_sync_status(repo_dir=ROOT_DIR):
    branch_res = _run_git(["branch", "--show-current"], cwd=repo_dir)
    branch = branch_res.stdout.strip() or "main"

    status_res = _run_git(["status", "--porcelain", "-uall"], cwd=repo_dir)
    lines = [line for line in status_res.stdout.splitlines() if line.strip()]
    changed_count = len(lines)
    changed_files = lines[:20]

    rev_res = _run_git(["rev-list", "--count", "@{u}..HEAD"], cwd=repo_dir)
    if rev_res.returncode == 0 and rev_res.stdout.strip().isdigit():
        unpushed_commits = int(rev_res.stdout.strip())
    else:
        unpushed_commits = 0

    log_res = _run_git(["log", "-1", "--format=%h • %cr • %s"], cwd=repo_dir)
    last_commit = _scrub_git_secrets(log_res.stdout.strip()) if log_res.returncode == 0 else ""

    return {
        "branch": branch,
        "changed_count": changed_count,
        "changed_files": changed_files,
        "unpushed_commits": unpushed_commits,
        "needs_sync": (changed_count > 0) or (unpushed_commits > 0),
        "last_commit": last_commit,
        "live_url": "https://rkiritoglu.github.io/Craft-Code/",
        "actions_url": "https://github.com/rkiritoglu/Craft-Code/actions",
    }


def sync_repo_to_github(commit_message="", repo_dir=ROOT_DIR, run_build=True):
    repo_path = Path(repo_dir).resolve()
    if run_build and repo_path == ROOT_DIR.resolve():
        build_site(include_drafts=True)

    msg = str(commit_message or "").strip()
    if not msg:
        msg = f"Site güncellemesi ({datetime.now().strftime('%Y-%m-%d %H:%M')})"

    status_res = _run_git(["status", "--porcelain", "-uall"], cwd=repo_path)
    if status_res.returncode != 0:
        raise RuntimeError(_scrub_git_secrets(status_res.stderr or status_res.stdout or "git status başarısız oldu."))

    dirty_lines = [line for line in status_res.stdout.splitlines() if line.strip()]
    committed = False

    if dirty_lines:
        add_res = _run_git(["add", "-A"], cwd=repo_path)
        if add_res.returncode != 0:
            raise RuntimeError(_scrub_git_secrets(add_res.stderr or add_res.stdout or "git add başarısız oldu."))

        uname = _run_git(["config", "user.name"], cwd=repo_path).stdout.strip()
        uemail = _run_git(["config", "user.email"], cwd=repo_path).stdout.strip()
        commit_cmd = ["commit", "-m", msg]
        if not uname or not uemail:
            commit_cmd = [
                "-c", "user.name=Craft&Code",
                "-c", "user.email=craftandcode@example.com",
                "commit", "-m", msg,
            ]
        commit_res = _run_git(commit_cmd, cwd=repo_path)
        if commit_res.returncode != 0:
            raise RuntimeError(_scrub_git_secrets(commit_res.stderr or commit_res.stdout or "git commit başarısız oldu."))
        committed = True

    rev_res = _run_git(["rev-list", "--count", "@{u}..HEAD"], cwd=repo_path)
    if rev_res.returncode == 0 and rev_res.stdout.strip().isdigit():
        unpushed = int(rev_res.stdout.strip())
    else:
        unpushed = 1 if committed else 0

    if not committed and unpushed == 0:
        return {
            "pushed": False,
            "committed": False,
            "message": "✅ Canlı site zaten güncel; gönderilecek yeni değişiklik yok.",
            **get_git_sync_status(repo_path),
        }

    branch = _run_git(["branch", "--show-current"], cwd=repo_path).stdout.strip() or "main"
    push_res = _run_git(["push", "origin", f"HEAD:{branch}"], cwd=repo_path, timeout=60)
    if push_res.returncode != 0:
        _run_git(["pull", "--rebase", "--autostash", "origin", branch], cwd=repo_path, timeout=60)
        push_res = _run_git(["push", "origin", f"HEAD:{branch}"], cwd=repo_path, timeout=60)
        if push_res.returncode != 0:
            raise RuntimeError(_scrub_git_secrets(push_res.stderr or push_res.stdout or "Git push başarısız oldu."))

    short_sha = _run_git(["rev-parse", "--short", "HEAD"], cwd=repo_path).stdout.strip()
    return {
        "pushed": True,
        "committed": committed,
        "commit": short_sha,
        "message": "🚀 Değişiklikler GitHub'a gönderildi! Yaklaşık 1 dakika içinde canlı sitede yayınlanacak.",
        **get_git_sync_status(repo_path),
    }

def _escape_yaml_scalar(value):
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\r\n", " ").replace("\n", " ")

def update_markdown_file(filepath, updates, new_body=None):
    text = filepath.read_text(encoding="utf-8")
    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.DOTALL)
    if not fm_match:
        return

    fm_lines = fm_match.group(1).splitlines()
    body = (new_body.strip() + "\n") if (isinstance(new_body, str) and new_body.strip()) else fm_match.group(2)
    new_fm_lines = []
    handled_keys = set()

    for line in fm_lines:
        if ":" in line:
            key, val = line.split(":", 1)
            key_strip = key.strip()
            if key_strip in updates and updates[key_strip] is not None:
                new_fm_lines.append(f'{key_strip}: "{_escape_yaml_scalar(updates[key_strip])}"')
                handled_keys.add(key_strip)
                continue
        new_fm_lines.append(line)

    for k, v in updates.items():
        if k not in handled_keys and v is not None:
            new_fm_lines.append(f'{k}: "{_escape_yaml_scalar(v)}"')

    new_text = "---\n" + "\n".join(new_fm_lines) + "\n---\n" + body
    filepath.write_text(new_text, encoding="utf-8")

class ReusableTCPServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

def get_running_studio_health(port):
    """Returns /api/health payload dict if Craft&Code Studio responds on port, else None."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            if isinstance(data, dict) and data.get("app") == "craft-and-code":
                return data
    except Exception:
        pass
    return None

def is_craft_and_code_running(port):
    """Checks whether Craft&Code Studio is already responding on the given port."""
    return get_running_studio_health(port) is not None

def stop_stale_studio_servers(port):
    """Stops older serve.py processes so a freshly updated server can bind the port."""
    stopped = False
    health = get_running_studio_health(port)
    pids = set()
    if health and isinstance(health.get("pid"), int) and health["pid"] != os.getpid():
        pids.add(health["pid"])
    try:
        res = subprocess.run(
            ["pgrep", "-f", "serve\\.py"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        for line in res.stdout.splitlines():
            if line.strip().isdigit():
                pid = int(line.strip())
                if pid != os.getpid():
                    pids.add(pid)
    except Exception:
        pass

    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
            stopped = True
        except Exception:
            pass

    if stopped:
        deadline = time.time() + 4.0
        while time.time() < deadline:
            if get_running_studio_health(port) is None:
                break
            time.sleep(0.15)
    return stopped

def open_studio_browser(url):
    """Opens the Studio URL in the desktop browser if a graphical session is available."""
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return
    try:
        xdg_open = shutil.which("xdg-open")
        if xdg_open:
            subprocess.Popen([xdg_open, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            webbrowser.open(url)
    except Exception:
        pass

def main():
    parser = argparse.ArgumentParser(description="Craft&Code Editorial Studio Server")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8008")), help="Primary port to bind")
    parser.add_argument("--open", action="store_true", help="Open Studio in default browser")
    parser.add_argument("--restart", action="store_true", help="Restart any existing Studio server before starting")
    args = parser.parse_args()

    preferred_port = args.port
    candidate_ports = [preferred_port] + [p for p in [8008, 8018, 8028, 8001] if p != preferred_port]

    health = get_running_studio_health(preferred_port)
    if health is not None:
        is_stale = (
            args.restart
            or int(health.get("api_version") or 0) < STUDIO_API_VERSION
            or int(health.get("serve_mtime") or 0) < SERVE_FILE_MTIME
        )
        if is_stale:
            print("🔄 Stüdyo sunucusu güncellendi; eski sunucu yeniden başlatılıyor...")
            stop_stale_studio_servers(preferred_port)
        else:
            studio_url = f"http://localhost:{preferred_port}/studio.html"
            print(f"✅ Craft&Code Stüdyo zaten güncel sürümle çalışıyor: {studio_url}")
            if args.open:
                open_studio_browser(studio_url)
            return

    print("=" * 65)
    print("  Craft&Code — Editoryal Stüdyo & Canlı Önizleme Sunucusu")
    print("=" * 65)

    build_site(include_drafts=True)

    httpd = None
    active_port = None

    for p in candidate_ports:
        try:
            httpd = ReusableTCPServer(("", p), CraftCodeHandler)
            active_port = p
            break
        except OSError:
            if p == preferred_port:
                print(f"⚠️ Uyarı: {preferred_port} portu başka bir uygulama tarafından kullanılıyor; alternatif port deneniyor...")
            continue

    if not httpd:
        print("❌ Hata: Uygun bir port bulunamadı!")
        sys.exit(1)

    studio_url = f"http://localhost:{active_port}/studio.html"
    print(f"\n🚀 Stüdyo & Önizleme hazır: {studio_url}")
    print(f"👉 Ana Sayfa: http://localhost:{active_port}/")
    print("\nDurdurmak için Ctrl + C tuşlarına basın.\n")

    if args.open:
        threading.Timer(0.6, open_studio_browser, args=(studio_url,)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nSunucu kapatıldı.")

if __name__ == "__main__":
    main()
