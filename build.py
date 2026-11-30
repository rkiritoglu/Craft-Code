#!/usr/bin/env python3
"""
Craft&Code Static Site Generator
Unified Bilingual (TR/EN) Engine with Curatorial Studio.
"""

import os
import sys
import re
import html
from html.parser import HTMLParser
import shutil
import json
from pathlib import Path
from datetime import datetime

ROOT_DIR = Path(__file__).resolve().parent
CONTENT_DIR = ROOT_DIR / "content"
PUBLIC_DIR = ROOT_DIR / "public"
DIST_DIR = ROOT_DIR / "dist"
TEMPLATES_DIR = ROOT_DIR / "templates"

BASE_PATH = os.environ.get("BASE_PATH", "").rstrip("/")
if not BASE_PATH and os.environ.get("GITHUB_ACTIONS") == "true":
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if repo and "/" in repo:
        repo_name = repo.split("/")[1]
        if not repo_name.endswith(".github.io"):
            BASE_PATH = f"/{repo_name}"

def parse_markdown(text):
    frontmatter = {}
    content = text

    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    if fm_match:
        fm_text = fm_match.group(1)
        content = text[fm_match.end():]
        for line in fm_text.splitlines():
            if ":" in line:
                key, val = line.split(":", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if val.lower() == "true":
                    val = True
                elif val.lower() == "false":
                    val = False
                elif val.startswith("[") and val.endswith("]"):
                    val = [item.strip().strip('"').strip("'") for item in val[1:-1].split(",") if item.strip()]
                frontmatter[key] = val

    lines = content.splitlines()
    html_parts = []
    in_list = False
    list_type = "ul"
    container_stack = []
    in_code = False
    code_lang = ""
    code_title = ""
    code_lines = []

    def close_list():
        nonlocal in_list
        if in_list:
            html_parts.append(f"</{list_type}>")
            in_list = False

    i = 0
    while i < len(lines):
        raw_line = lines[i]
        stripped = raw_line.strip()

        if in_code:
            if stripped.startswith("```"):
                code_text = "\n".join(code_lines)
                lang_label = html.escape((code_lang or "code").upper())
                lang_cls = re.sub(r"[^a-zA-Z0-9_-]", "", code_lang or "text")
                title_html = f'<span class="code-title">{html.escape(code_title)}</span>' if code_title else ""
                html_parts.append(
                    f'<div class="code-study">'
                    f'<div class="code-study-header"><span class="code-lang">{lang_label}</span>{title_html}</div>'
                    f'<pre><code class="language-{lang_cls}">{html.escape(code_text)}</code></pre>'
                    f'</div>'
                )
                in_code = False
                code_lang = ""
                code_title = ""
                code_lines = []
            else:
                code_lines.append(raw_line)
            i += 1
            continue

        if stripped.startswith("```"):
            close_list()
            fence_rest = stripped[3:].strip()
            code_lang = ""
            code_title = ""
            m_fence = re.match(r'^([^\s"]+)?(?:\s+title="(.*?)")?', fence_rest)
            if m_fence:
                code_lang = (m_fence.group(1) or "").strip()
                code_title = (m_fence.group(2) or "").strip()
            in_code = True
            code_lines = []
            i += 1
            continue

        if not stripped:
            close_list()
            i += 1
            continue

        if stripped.startswith(":::curatorial"):
            close_list()
            badge_text = stripped.replace(":::curatorial", "", 1).strip() or "Curatorial Note"
            html_parts.append(f'<div class="curatorial-box"><span class="badge">{html.escape(badge_text)}</span>')
            container_stack.append("curatorial")
            i += 1
            continue
        elif stripped.startswith(":::bridge"):
            close_list()
            badge_text = stripped.replace(":::bridge", "", 1).strip() or "Zanaattan Koda Köprü"
            html_parts.append(f'<div class="bridge-box"><span class="badge">{html.escape(badge_text)}</span>')
            container_stack.append("bridge")
            i += 1
            continue
        elif stripped.startswith(":::gallery"):
            close_list()
            html_parts.append('<div class="article-gallery">')
            container_stack.append("gallery")
            i += 1
            continue
        elif stripped == ":::":
            close_list()
            if container_stack:
                container_stack.pop()
                html_parts.append('</div>')
            i += 1
            continue

        if stripped in ("---", "***"):
            close_list()
            html_parts.append('<hr class="editorial-divider">')
            i += 1
            continue

        # Markdown Table
        if (
            stripped.startswith("|")
            and stripped.endswith("|")
            and i + 1 < len(lines)
            and re.match(r"^\|[\s:-]+(?:\|[\s:-]+)+\|$", lines[i + 1].strip())
        ):
            close_list()
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            t_html = ['<div class="table-wrap"><table class="craft-code-table"><thead><tr>']
            for h in headers:
                t_html.append(f"<th>{format_inline(h)}</th>")
            t_html.append("</tr></thead><tbody>")
            i += 2
            while i < len(lines):
                row_s = lines[i].strip()
                if not (row_s.startswith("|") and row_s.endswith("|")):
                    break
                cells = [c.strip() for c in row_s.strip("|").split("|")]
                t_html.append("<tr>")
                for c in cells:
                    t_html.append(f"<td>{format_inline(c)}</td>")
                t_html.append("</tr>")
                i += 1
            t_html.append("</tbody></table></div>")
            html_parts.append("".join(t_html))
            continue

        h3_match = re.match(r"^###\s+(.*)", stripped)
        h2_match = re.match(r"^##\s+(.*)", stripped)
        h1_match = re.match(r"^#\s+(.*)", stripped)

        if h3_match:
            close_list()
            html_parts.append(f"<h3>{format_inline(h3_match.group(1))}</h3>")
            i += 1
            continue
        if h2_match:
            close_list()
            html_parts.append(f"<h2>{format_inline(h2_match.group(1))}</h2>")
            i += 1
            continue
        if h1_match:
            close_list()
            html_parts.append(f"<h1>{format_inline(h1_match.group(1))}</h1>")
            i += 1
            continue

        if stripped.startswith(">"):
            close_list()
            quote_text = stripped.lstrip(">").strip()
            if " -- " in quote_text:
                q, cite = quote_text.split(" -- ", 1)
                html_parts.append(f"<blockquote><p>{format_inline(q)}</p><cite>— {format_inline(cite)}</cite></blockquote>")
            else:
                html_parts.append(f"<blockquote><p>{format_inline(quote_text)}</p></blockquote>")
            i += 1
            continue

        if stripped.startswith("- ") or stripped.startswith("* "):
            if not in_list or list_type != "ul":
                close_list()
                in_list = True
                list_type = "ul"
                html_parts.append("<ul>")
            html_parts.append(f"<li>{format_inline(stripped[2:])}</li>")
            i += 1
            continue

        num_match = re.match(r"^\d+\.\s+(.*)", stripped)
        if num_match:
            if not in_list or list_type != "ol":
                close_list()
                in_list = True
                list_type = "ol"
                html_parts.append("<ol>")
            html_parts.append(f"<li>{format_inline(num_match.group(1))}</li>")
            i += 1
            continue

        close_list()

        fig_match = re.match(r'^!\[(.*?)\]\((.*?)(?:\s+"(.*?)")?\)$', stripped)
        if fig_match:
            alt = html.escape(fig_match.group(1))
            src = fig_match.group(2).strip()
            if src.startswith("/") and BASE_PATH and not src.startswith(f"{BASE_PATH}/"):
                src = f"{BASE_PATH}{src}"
            meta = fig_match.group(3) or ""
            caption = meta
            credit = ""
            if "|" in meta:
                caption, credit = [x.strip() for x in meta.split("|", 1)]

            fig_html = f'<figure class="article-figure"><img src="{html.escape(src)}" alt="{alt}" loading="lazy"/>'
            if caption or credit:
                fig_html += f'<figcaption><strong>{format_inline(caption)}</strong>'
                if credit:
                    fig_html += f'<span class="credit">{format_inline(credit)}</span>'
                fig_html += '</figcaption>'
            fig_html += '</figure>'
            html_parts.append(fig_html)
            i += 1
            continue

        html_parts.append(f"<p>{format_inline(stripped)}</p>")
        i += 1

    close_list()
    while container_stack:
        container_stack.pop()
        html_parts.append('</div>')

    return frontmatter, "\n".join(html_parts)

def format_inline(text):
    placeholders = []

    def _replace_code(match):
        idx = len(placeholders)
        placeholders.append(f"<code>{html.escape(match.group(1))}</code>")
        return f"\x00CODE{idx}\x00"

    text = re.sub(r"`([^`]+)`", _replace_code, text)
    text = re.sub(r"\*\*\*(.*?)\*\*\*", r"<strong><em>\1</em></strong>", text)
    text = re.sub(r"\*\*(.*?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*(.*?)\*", r"<em>\1</em>", text)
    text = re.sub(r"\[(.*?)\]\((.*?)\)", r'<a href="\2">\1</a>', text)

    for idx, code_html in enumerate(placeholders):
        text = text.replace(f"\x00CODE{idx}\x00", code_html)
    return text


VOID_HTML_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img",
    "input", "link", "meta", "param", "source", "track", "wbr",
}


class _HtmlNode:
    __slots__ = ("tag", "attrs", "children")

    def __init__(self, tag, attrs=None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children = []


class _TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = _HtmlNode("root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        node = _HtmlNode(t, {k.lower(): (v or "") for k, v in attrs})
        self.stack[-1].children.append(node)
        if t not in VOID_HTML_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        t = tag.lower()
        node = _HtmlNode(t, {k.lower(): (v or "") for k, v in attrs})
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in VOID_HTML_TAGS:
            return
        for idx in range(len(self.stack) - 1, 0, -1):
            if self.stack[idx].tag == t:
                del self.stack[idx:]
                break

    def handle_data(self, data):
        if data:
            self.stack[-1].children.append(data)


def _node_classes(node):
    if not isinstance(node, _HtmlNode):
        return set()
    return {c for c in node.attrs.get("class", "").split() if c}


def _is_editor_ui_node(node):
    if not isinstance(node, _HtmlNode):
        return False
    if node.attrs.get("data-editor-ui") == "1":
        return True
    classes = _node_classes(node)
    return bool(classes & {"editor-ui-only", "inline-insert-slot", "inline-figure-toolbar"})


def _find_first(node, tag=None, cls=None):
    for ch in node.children:
        if not isinstance(ch, _HtmlNode) or _is_editor_ui_node(ch):
            continue
        if (tag is None or ch.tag == tag) and (cls is None or cls in _node_classes(ch)):
            return ch
        found = _find_first(ch, tag=tag, cls=cls)
        if found is not None:
            return found
    return None


def _find_all(node, tag=None, cls=None):
    matches = []
    for ch in node.children:
        if not isinstance(ch, _HtmlNode) or _is_editor_ui_node(ch):
            continue
        if (tag is None or ch.tag == tag) and (cls is None or cls in _node_classes(ch)):
            matches.append(ch)
        matches.extend(_find_all(ch, tag=tag, cls=cls))
    return matches


def _collect_raw_text(node):
    if isinstance(node, str):
        return node
    if _is_editor_ui_node(node):
        return ""
    if node.tag == "br":
        return "\n"
    return "".join(_collect_raw_text(ch) for ch in node.children)


def _clean_img_src(src):
    s = str(src or "").strip()
    if BASE_PATH and s.startswith(f"{BASE_PATH}/"):
        s = s[len(BASE_PATH):]
    if s.startswith("/images/") and "?" in s:
        s = s.split("?", 1)[0]
    return s


def _wrap_emphasis(inner, marker):
    if not inner:
        return ""
    lead = " " if inner[0].isspace() else ""
    trail = " " if inner[-1].isspace() else ""
    core = inner.strip()
    if not core:
        return inner
    return f"{lead}{marker}{core}{marker}{trail}"


def _serialize_inline(node, split_br=False):
    """Serializes inline HTML nodes into Craft&Code inline Markdown."""
    if split_br:
        parts = [""]

        def _walk_split(cur):
            if isinstance(cur, str):
                txt = cur.replace("\xa0", " ")
                txt = re.sub(r"\s+", " ", txt)
                parts[-1] += txt
                return
            if _is_editor_ui_node(cur):
                return
            if cur.tag == "br":
                parts.append("")
                return
            parts[-1] += _serialize_inline(cur, split_br=False)

        for ch in node.children:
            _walk_split(ch)
        return [re.sub(r" +", " ", p).strip() for p in parts if p.strip()]

    if isinstance(node, str):
        txt = node.replace("\xa0", " ")
        return re.sub(r"\s+", " ", txt)

    if _is_editor_ui_node(node):
        return ""

    t = node.tag
    if t == "br":
        return "\n"
    if t == "code":
        raw = _collect_raw_text(node).replace("\xa0", " ").replace("\n", " ").strip()
        return f"`{raw}`" if raw else ""

    inner = "".join(_serialize_inline(ch) for ch in node.children)

    if t in ("strong", "b"):
        non_ws = [
            ch for ch in node.children
            if not (isinstance(ch, str) and not ch.strip()) and not _is_editor_ui_node(ch)
        ]
        if len(non_ws) == 1 and isinstance(non_ws[0], _HtmlNode) and non_ws[0].tag in ("em", "i"):
            em_inner = "".join(_serialize_inline(ch) for ch in non_ws[0].children)
            return _wrap_emphasis(em_inner, "***")
        return _wrap_emphasis(inner, "**")

    if t in ("em", "i"):
        non_ws = [
            ch for ch in node.children
            if not (isinstance(ch, str) and not ch.strip()) and not _is_editor_ui_node(ch)
        ]
        if len(non_ws) == 1 and isinstance(non_ws[0], _HtmlNode) and non_ws[0].tag in ("strong", "b"):
            st_inner = "".join(_serialize_inline(ch) for ch in non_ws[0].children)
            return _wrap_emphasis(st_inner, "***")
        return _wrap_emphasis(inner, "*")

    if t == "a":
        href = node.attrs.get("href", "").strip()
        txt = inner.strip()
        if href:
            return f"[{txt}]({href})"
        return txt

    return inner


def _serialize_figure(fig_node):
    img = _find_first(fig_node, tag="img")
    if img is None:
        return ""
    src = _clean_img_src(img.attrs.get("src", ""))
    if not src:
        return ""
    alt = img.attrs.get("alt", "").replace('"', "'").replace("\n", " ").strip()

    caption = ""
    credit = ""
    figcap = _find_first(fig_node, tag="figcaption")
    if figcap is not None:
        credit_node = _find_first(figcap, tag="span", cls="credit")
        if credit_node is not None:
            credit = "".join(_serialize_inline(ch) for ch in credit_node.children).strip()
            credit = re.sub(r"\s+", " ", credit).replace('"', "'")

        strong_node = None
        for ch in figcap.children:
            if isinstance(ch, _HtmlNode) and ch.tag == "strong" and not _is_editor_ui_node(ch):
                strong_node = ch
                break
        if strong_node is not None:
            caption = "".join(_serialize_inline(ch) for ch in strong_node.children).strip()
        else:
            cap_parts = []
            for ch in figcap.children:
                if isinstance(ch, _HtmlNode) and (ch is credit_node or "credit" in _node_classes(ch)):
                    continue
                cap_parts.append(_serialize_inline(ch))
            caption = "".join(cap_parts).strip()
        caption = re.sub(r"\s+", " ", caption).replace('"', "'")

    if caption and credit:
        meta = f' "{caption} | {credit}"'
    elif caption:
        meta = f' "{caption}"'
    elif credit:
        meta = f' " | {credit}"'
    else:
        meta = ""

    return f"![{alt}]({src}{meta})"


def _serialize_table(table_node):
    thead = _find_first(table_node, tag="thead")
    tbody = _find_first(table_node, tag="tbody")

    header_cells = []
    if thead is not None:
        tr = _find_first(thead, tag="tr")
        if tr is not None:
            for cell in tr.children:
                if isinstance(cell, _HtmlNode) and cell.tag in ("th", "td"):
                    txt = re.sub(r"\s+", " ", "".join(_serialize_inline(c) for c in cell.children)).strip()
                    header_cells.append(txt)

    body_rows = []
    row_container = tbody if tbody is not None else table_node
    for tr in _find_all(row_container, tag="tr"):
        if thead is not None and tr in _find_all(thead, tag="tr"):
            continue
        cells = []
        for cell in tr.children:
            if isinstance(cell, _HtmlNode) and cell.tag in ("td", "th"):
                txt = re.sub(r"\s+", " ", "".join(_serialize_inline(c) for c in cell.children)).strip()
                cells.append(txt)
        if cells:
            if not header_cells:
                header_cells = cells
            else:
                body_rows.append(cells)

    if not header_cells:
        return ""

    lines = [
        "| " + " | ".join(header_cells) + " |",
        "| " + " | ".join([":---"] * len(header_cells)) + " |",
    ]
    for r in body_rows:
        padded = r + [""] * max(0, len(header_cells) - len(r))
        lines.append("| " + " | ".join(padded[:len(header_cells)]) + " |")
    return "\n".join(lines)


def _serialize_blocks(children, skip_badge=False):
    blocks = []
    for ch in children:
        if isinstance(ch, str):
            txt = re.sub(r"\s+", " ", ch.replace("\xa0", " ")).strip()
            if txt:
                blocks.append(txt)
            continue

        if _is_editor_ui_node(ch):
            continue

        t = ch.tag
        classes = _node_classes(ch)

        if skip_badge and t == "span" and "badge" in classes:
            skip_badge = False
            continue

        if t == "div" and "code-study" in classes:
            code_node = _find_first(ch, tag="code")
            lang_node = _find_first(ch, tag="span", cls="code-lang")
            title_node = _find_first(ch, tag="span", cls="code-title")

            code_cls = code_node.attrs.get("class", "") if code_node else ""
            m_lang = re.search(r"language-([a-zA-Z0-9_-]+)", code_cls)
            lang = m_lang.group(1) if m_lang else ""
            lang_label = _collect_raw_text(lang_node).strip().upper() if lang_node else ""
            if lang == "text" and lang_label == "CODE":
                lang = ""

            title = _collect_raw_text(title_node).strip() if title_node else ""
            raw_code = _collect_raw_text(code_node) if code_node else ""
            raw_code = raw_code.strip("\r\n")
            fence_head = lang
            if title:
                safe_title = title.replace('"', "'")
                fence_head = f'{lang} title="{safe_title}"' if lang else f'title="{safe_title}"'
            blocks.append(f"```{fence_head}\n{raw_code}\n```")
            continue

        if t == "div" and "curatorial-box" in classes:
            badge_node = _find_first(ch, tag="span", cls="badge")
            badge = _collect_raw_text(badge_node).strip() if badge_node else "Curatorial Note"
            inner_md = _serialize_blocks(ch.children, skip_badge=True)
            blocks.append(f":::curatorial {badge}\n{inner_md}\n:::" if inner_md else f":::curatorial {badge}\n:::")
            continue

        if t == "div" and "bridge-box" in classes:
            badge_node = _find_first(ch, tag="span", cls="badge")
            badge = _collect_raw_text(badge_node).strip() if badge_node else "Zanaattan Koda Köprü"
            inner_md = _serialize_blocks(ch.children, skip_badge=True)
            blocks.append(f":::bridge {badge}\n{inner_md}\n:::" if inner_md else f":::bridge {badge}\n:::")
            continue

        if t == "div" and "article-gallery" in classes:
            inner_md = _serialize_blocks(ch.children)
            blocks.append(f":::gallery\n{inner_md}\n:::" if inner_md else ":::gallery\n:::")
            continue

        if t == "div" and "table-wrap" in classes:
            tbl = _find_first(ch, tag="table")
            if tbl is not None:
                tbl_md = _serialize_table(tbl)
                if tbl_md:
                    blocks.append(tbl_md)
            continue

        if t == "table":
            tbl_md = _serialize_table(ch)
            if tbl_md:
                blocks.append(tbl_md)
            continue

        if t == "hr":
            blocks.append("---")
            continue

        if t in ("h1", "h2", "h3"):
            hashes = "#" * int(t[1])
            txt = re.sub(r"\s+", " ", "".join(_serialize_inline(c) for c in ch.children)).strip()
            if txt:
                blocks.append(f"{hashes} {txt}")
            continue

        if t == "blockquote":
            p_node = _find_first(ch, tag="p")
            cite_node = _find_first(ch, tag="cite")
            if p_node is not None:
                q_txt = re.sub(r"\s+", " ", "".join(_serialize_inline(c) for c in p_node.children)).strip()
            else:
                q_parts = [
                    _serialize_inline(c) for c in ch.children
                    if not (isinstance(c, _HtmlNode) and c is cite_node)
                ]
                q_txt = re.sub(r"\s+", " ", "".join(q_parts)).strip()
            c_txt = ""
            if cite_node is not None:
                c_txt = re.sub(r"\s+", " ", "".join(_serialize_inline(c) for c in cite_node.children)).strip()
                c_txt = re.sub(r"^(?:—|--|-)\s*", "", c_txt).strip()
            if q_txt:
                blocks.append(f"> {q_txt} -- {c_txt}" if c_txt else f"> {q_txt}")
            continue

        if t in ("ul", "ol"):
            items = []
            idx = 1
            for li in ch.children:
                if isinstance(li, _HtmlNode) and li.tag == "li" and not _is_editor_ui_node(li):
                    li_txt = re.sub(r"\s+", " ", "".join(_serialize_inline(c) for c in li.children)).strip()
                    if li_txt:
                        prefix = f"{idx}." if t == "ol" else "-"
                        items.append(f"{prefix} {li_txt}")
                        idx += 1
            if items:
                blocks.append("\n".join(items))
            continue

        if t == "figure":
            fig_md = _serialize_figure(ch)
            if fig_md:
                blocks.append(fig_md)
            continue

        if t == "p":
            paras = _serialize_inline(ch, split_br=True)
            blocks.extend(paras)
            continue

        if t == "div":
            has_block = any(
                isinstance(gc, _HtmlNode)
                and gc.tag in ("p", "h1", "h2", "h3", "figure", "blockquote", "ul", "ol", "table", "hr", "div")
                for gc in ch.children
            )
            if has_block:
                inner_md = _serialize_blocks(ch.children)
                if inner_md:
                    blocks.append(inner_md)
            else:
                paras = _serialize_inline(ch, split_br=True)
                blocks.extend(paras)
            continue

        # Generic fallback element
        paras = _serialize_inline(ch, split_br=True)
        blocks.extend(paras)

    return "\n\n".join(blocks)


def html_to_markdown(html_text):
    """Converts rendered/edited Craft&Code article HTML back into canonical Markdown."""
    if not isinstance(html_text, str) or not html_text.strip():
        return ""
    builder = _TreeBuilder()
    builder.feed(html_text)
    builder.close()
    return _serialize_blocks(builder.root.children).strip()

def calculate_reading_time(text):
    clean = re.sub(r"^---\s*\n.*?\n---\s*\n", "", text, flags=re.DOTALL)
    clean = re.sub(r"```[\s\S]*?```", " ", clean)
    words = len(re.findall(r"\w+", clean))
    return max(1, round(words / 180))

def build_site(include_drafts=True):
    print("✨ Building Craft&Code...")
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    for child in list(DIST_DIR.iterdir()):
        try:
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
        except Exception:
            pass

    if PUBLIC_DIR.exists():
        shutil.copytree(PUBLIC_DIR, DIST_DIR, dirs_exist_ok=True)

    base_tpl = (TEMPLATES_DIR / "base.html").read_text(encoding="utf-8").replace("{{BASE_PATH}}", BASE_PATH)
    index_tpl = (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8").replace("{{BASE_PATH}}", BASE_PATH)
    article_tpl = (TEMPLATES_DIR / "article.html").read_text(encoding="utf-8").replace("{{BASE_PATH}}", BASE_PATH)
    studio_tpl = (TEMPLATES_DIR / "studio.html").read_text(encoding="utf-8").replace("{{BASE_PATH}}", BASE_PATH)

    search_dirs = [CONTENT_DIR / "published"]
    if include_drafts:
        search_dirs.append(CONTENT_DIR / "drafts")

    articles_map = {}

    for s_dir in search_dirs:
        if not s_dir.exists():
            continue
        is_dir_draft = "drafts" in s_dir.parts

        for lang in ["tr", "en"]:
            lang_dir = s_dir / lang
            if not lang_dir.exists():
                continue
            for md_file in lang_dir.glob("*.md"):
                raw_text = md_file.read_text(encoding="utf-8")
                fm, html_body = parse_markdown(raw_text)
                slug = fm.get("slug", md_file.stem)
                file_is_draft = is_dir_draft and (fm.get("draft") is not False)

                if slug not in articles_map:
                    articles_map[slug] = {
                        "slug": slug,
                        "is_draft": file_is_draft,
                        "date": fm.get("date", datetime.now().strftime("%Y-%m-%d")),
                        "cover_image": fm.get("cover_image", "/images/weaving-and-code-cover.jpg"),
                        "tr": {},
                        "en": {}
                    }
                else:
                    if not file_is_draft:
                        articles_map[slug]["is_draft"] = False
                
                articles_map[slug][lang] = {
                    "title": fm.get("title", ""),
                    "subtitle": fm.get("subtitle", ""),
                    "summary": fm.get("summary", ""),
                    "author": fm.get("author", "Craft&Code Araştırma Masası" if lang == "tr" else "Craft&Code Editorial Desk"),
                    "tags": fm.get("tags", []),
                    "caption": fm.get("cover_caption", ""),
                    "credit": fm.get("cover_credit", ""),
                    "reading_time": calculate_reading_time(raw_text),
                    "html": html_body,
                    "filepath": md_file
                }
                if fm.get("cover_image"):
                    articles_map[slug]["cover_image"] = fm.get("cover_image")

    articles_list = list(articles_map.values())
    articles_list.sort(key=lambda x: str(x.get("date", "")), reverse=True)

    def _fold_search(text):
        t = str(text or "").lower()
        tr_map = str.maketrans({
            "ç": "c", "ğ": "g", "ı": "i", "i": "i", "İ": "i",
            "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u",
        })
        return t.translate(tr_map)

    topics_menu_items = []
    for art in articles_list:
        slug = art["slug"]
        tr_data = art.get("tr", {})
        en_data = art.get("en", {})
        url = f"{BASE_PATH}/yazi/{slug}.html"
        tr_title = tr_data.get("title", slug)
        en_title = en_data.get("title", tr_title)
        tr_tags = tr_data.get("tags", [])
        en_tags = en_data.get("tags", [])
        tr_cat = tr_tags[0] if tr_tags else "ARAŞTIRMA"
        en_cat = en_tags[0] if en_tags else "RESEARCH"

        search_blob = " ".join([
            slug.replace("-", " "),
            tr_title,
            en_title,
            tr_data.get("subtitle", ""),
            en_data.get("subtitle", ""),
            tr_data.get("summary", ""),
            en_data.get("summary", ""),
            " ".join(tr_tags),
            " ".join(en_tags),
        ])
        folded_blob = html.escape(_fold_search(search_blob), quote=True)

        topics_menu_items.append(
            f'<a class="topics-item" href="{url}" role="menuitem" data-search="{folded_blob}">'
            f'  <div class="topics-item-meta">'
            f'    <span class="topics-item-tag"><span class="lang-tr">{html.escape(tr_cat)}</span><span class="lang-en" style="display:none;">{html.escape(en_cat)}</span></span>'
            f'    <span class="topics-item-time"><span class="lang-tr">{tr_data.get("reading_time", 5)} dk</span><span class="lang-en" style="display:none;">{en_data.get("reading_time", 5)} min</span></span>'
            f'  </div>'
            f'  <div class="topics-item-title">'
            f'    <span class="lang-tr">{html.escape(tr_title)}</span>'
            f'    <span class="lang-en" style="display:none;">{html.escape(en_title)}</span>'
            f'  </div>'
            f'</a>'
        )

    base_tpl = base_tpl.replace("{{TOPICS_MENU_ITEMS}}", "\n".join(topics_menu_items))
    base_tpl = base_tpl.replace("{{TOPICS_COUNT}}", str(len(articles_list)))

    out_articles_dir = DIST_DIR / "yazi"
    out_articles_dir.mkdir(parents=True, exist_ok=True)

    for art in articles_list:
        slug = art["slug"]
        tr_data = art.get("tr", {})
        en_data = art.get("en", {})

        if art["is_draft"]:
            draft_banner_html = f'''<div class="draft-banner">
    <div style="display:flex; justify-content:space-between; align-items:center; width:100%; flex-wrap:wrap; gap:0.6rem;">
      <div>
        <span class="lang-tr"><strong>⚠️ TASLAK ÖNİZLEME MODU</strong> — Bu yazı henüz internette canlıda değildir. İnceleyip düzenleyebilir veya doğrudan yayına alabilirsiniz.</span>
        <span class="lang-en" style="display:none;"><strong>⚠️ DRAFT PREVIEW MODE</strong> — This piece is not yet live. You can review, edit or publish it.</span>
      </div>
      <button class="editor-btn primary" onclick="publishCurrentArticle('{slug}')" style="background:#047857; color:#fff; border-color:#047857; padding:0.4rem 0.85rem; font-size:0.82rem; cursor:pointer;">
        <span>🚀</span> <span class="lang-tr">Bu Yazıyı Yayına Al</span><span class="lang-en" style="display:none;">Publish This Article</span>
      </button>
    </div>
  </div>'''
            publish_toolbar_btn = f'''<button class="editor-btn" onclick="publishCurrentArticle('{slug}')" style="background:#047857; color:#ffffff; border-color:#047857;">
    <span>🚀</span>
    <span class="lang-tr">Yayına Al</span>
    <span class="lang-en" style="display:none;">Publish</span>
  </button>'''
        else:
            draft_banner_html = ""
            publish_toolbar_btn = ""

        cover_img = art["cover_image"]
        if cover_img.startswith("/") and BASE_PATH and not cover_img.startswith(f"{BASE_PATH}/"):
            cover_img = f"{BASE_PATH}{cover_img}"

        body = article_tpl
        replacements = {
            "{{SLUG}}": slug,
            "{{DATE}}": str(art["date"]),
            "{{COVER_IMAGE}}": cover_img,
            "{{BASE_PATH}}": BASE_PATH,
            "{{DRAFT_BANNER}}": draft_banner_html,
            "{{PUBLISH_TOOLBAR_BTN}}": publish_toolbar_btn,
            "{{TITLE_TR}}": tr_data.get("title", ""),
            "{{SUBTITLE_TR}}": tr_data.get("subtitle", ""),
            "{{AUTHOR_TR}}": tr_data.get("author", "Craft&Code"),
            "{{READING_TIME_TR}}": f"{tr_data.get('reading_time', 5)} dk",
            "{{TAGS_TR}}": " ".join([f'<span class="tag">#{t}</span>' for t in tr_data.get("tags", [])]),
            "{{COVER_CAPTION_TR}}": tr_data.get("caption", ""),
            "{{COVER_CREDIT_TR}}": tr_data.get("credit", ""),
            "{{CONTENT_TR}}": tr_data.get("html", ""),

            "{{TITLE_EN}}": en_data.get("title", tr_data.get("title", "")),
            "{{SUBTITLE_EN}}": en_data.get("subtitle", tr_data.get("subtitle", "")),
            "{{AUTHOR_EN}}": en_data.get("author", "Craft&Code"),
            "{{READING_TIME_EN}}": f"{en_data.get('reading_time', 5)} min read",
            "{{TAGS_EN}}": " ".join([f'<span class="tag">#{t}</span>' for t in en_data.get("tags", [])]),
            "{{COVER_CAPTION_EN}}": en_data.get("caption", tr_data.get("caption", "")),
            "{{COVER_CREDIT_EN}}": en_data.get("credit", tr_data.get("credit", "")),
            "{{CONTENT_EN}}": en_data.get("html", ""),
        }
        for k, v in replacements.items():
            body = body.replace(k, str(v))

        page = base_tpl
        page = page.replace("{{PAGE_TITLE}}", f"{tr_data.get('title', 'Craft&Code')} — Craft&Code")
        page = page.replace("{{MAIN_CONTENT}}", body)

        out_file = out_articles_dir / f"{slug}.html"
        out_file.write_text(page, encoding="utf-8")
        print(f"  ✓ Rendered unified article: {out_file.relative_to(DIST_DIR)}")

        # Redirects for /tr/ and /en/
        for p_sub in [DIST_DIR / "tr" / "yazilar", DIST_DIR / "en" / "articles"]:
            p_sub.mkdir(parents=True, exist_ok=True)
            r_html = f'<!DOCTYPE html><html><head><meta http-equiv="refresh" content="0; url={BASE_PATH}/yazi/{slug}.html"></head><body><script>window.location.replace("{BASE_PATH}/yazi/{slug}.html");</script></body></html>'
            (p_sub / f"{slug}.html").write_text(r_html, encoding="utf-8")

    # Render Unified Index Page
    cards_html = []
    for art in articles_list:
        slug = art["slug"]
        tr_data = art.get("tr", {})
        en_data = art.get("en", {})
        url = f"{BASE_PATH}/yazi/{slug}.html"
        card_img = art["cover_image"]
        if card_img.startswith("/") and BASE_PATH and not card_img.startswith(f"{BASE_PATH}/"):
            card_img = f"{BASE_PATH}{card_img}"

        card = f'''<article class="article-card">
          <a href="{url}" class="card-image-wrap">
            <img src="{card_img}" alt="{tr_data.get('title', '')}" loading="lazy"/>
          </a>
          <div class="card-content">
            <div class="card-meta">
              <span class="lang-tr">{tr_data.get('tags', ['ARAŞTIRMA'])[0] if tr_data.get('tags') else 'ARAŞTIRMA'}</span>
              <span class="lang-en" style="display:none;">{en_data.get('tags', ['RESEARCH'])[0] if en_data.get('tags') else 'RESEARCH'}</span>
              <span>•</span>
              <span class="date">{art['date']}</span>
              <span>•</span>
              <span class="lang-tr">{tr_data.get('reading_time', 5)} dk okuma</span>
              <span class="lang-en" style="display:none;">{en_data.get('reading_time', 5)} min read</span>
            </div>
            <h2>
              <a href="{url}">
                <span class="lang-tr">{tr_data.get('title', '')}</span>
                <span class="lang-en" style="display:none;">{en_data.get('title', tr_data.get('title', ''))}</span>
              </a>
            </h2>
            <p class="summary">
              <span class="lang-tr">{tr_data.get('summary', '')}</span>
              <span class="lang-en" style="display:none;">{en_data.get('summary', '')}</span>
            </p>
          </div>
        </article>'''
        cards_html.append(card)

    index_body = index_tpl.replace("{{ARTICLE_CARDS}}", "\n".join(cards_html))
    index_page = base_tpl.replace("{{PAGE_TITLE}}", "Craft&Code — Art, Craft & Computational Inquiries")
    index_page = index_page.replace("{{MAIN_CONTENT}}", index_body)
    (DIST_DIR / "index.html").write_text(index_page, encoding="utf-8")

    # Render Studio Page
    from content_generator import get_active_proposals, get_proposal_stats
    active_topics = get_active_proposals()
    proposal_stats = get_proposal_stats()

    topic_cards_html = []
    for item in active_topics:
        t_id_esc = html.escape(item["id"], quote=True)
        t_cat_esc = html.escape(item["category"], quote=True)
        t_title_esc = html.escape(item["title"], quote=True)
        t_thesis_esc = html.escape(item["thesis"], quote=True)
        t_cases_esc = html.escape(item["cases"], quote=True)
        card = f'''<div class="topic-card" id="card-{t_id_esc}">
          <div>
            <div class="card-top-bar">
              <span class="category-pill">{t_cat_esc}</span>
              <button class="btn-dismiss-topic" data-topic-id="{t_id_esc}" onclick="dismissTopic(this.dataset.topicId)" title="Bu öneriyi kaldır">✕</button>
            </div>
            <h3>{t_title_esc}</h3>
            <p class="thesis">{t_thesis_esc}</p>
            <div class="detail-box">
              <strong>Vakalar:</strong> {t_cases_esc}
            </div>
          </div>
          <button class="btn-approve" data-topic-id="{t_id_esc}" data-topic-title="{t_title_esc}" onclick="approveTopic(this.dataset.topicId, this.dataset.topicTitle)">
            <span>🚀</span> Bu Konuyu Onayla &amp; Üret
          </button>
        </div>'''
        topic_cards_html.append(card)

    if not topic_cards_html:
        topic_cards_html.append('''<div class="topics-empty-state">
          <h3>📚 Tüm Katalog Konuları Tamamlandı</h3>
          <p>Editoryal katalogdaki tüm zanaat disiplinleri taslağa alındı veya yayınlandı. Yukarıdaki <strong>Yeni Konu Önerileri Keşfet (AI)</strong> düğmesiyle kaldırılan önerileri yeniden açabilir ya da yeni araştırma başlıkları ekleyebilirsiniz.</p>
        </div>''')

    rows_html = []
    for art in articles_list:
        slug = art["slug"]
        tr_data = art.get("tr", {})
        title_escaped = tr_data.get('title', slug).replace("'", "\\'")
        if art["is_draft"]:
            status_cls = "draft"
            status_txt = "TASLAK"
            pub_btn = f'<button class="action-btn publish" onclick="publishArticle(\'{slug}\')">🚀 Yayına Al</button>'
        else:
            status_cls = "published"
            status_txt = "● YAYINDA"
            pub_btn = f'<button class="action-btn" onclick="unpublishArticle(\'{slug}\')" style="color:#047857;border-color:#a7f3d0;" title="Yazıyı tekrar taslak moduna al">↩️ Taslağa Al</button>'

        art_url = f"{BASE_PATH}/yazi/{slug}.html"
        row = f'''<tr>
          <td>
            <a href="{art_url}" style="text-decoration:none; color:inherit;">
              <strong>{tr_data.get('title', slug)}</strong>
            </a><br>
            <small style="color:var(--text-muted);font-family:var(--font-mono);">{art_url}</small>
          </td>
          <td><span class="status-badge {status_cls}">{status_txt}</span></td>
          <td>{art['date']}</td>
          <td>
            <div class="actions-cell">
              <a class="action-btn" href="{art_url}">👁️ Aç</a>
              <a class="action-btn" href="{art_url}?edit=1" title="Yazı içine görsel ekle ve metni düzenle">✏️ Düzenle &amp; Görsel</a>
              {pub_btn}
              <button class="action-btn" onclick="openShortsModal('{slug}')" style="background:#6d28d9; color:#ffffff; border-color:#6d28d9;" title="YouTube Shorts videosu üret ve izle">🎬 Shorts</button>
              <button class="action-btn delete" onclick="deleteArticle('{slug}', '{title_escaped}')">🗑️ Sil</button>
            </div>
          </td>
        </tr>'''
        rows_html.append(row)

    studio_page = studio_tpl.replace("{{TOPIC_CARDS}}", "\n".join(topic_cards_html))
    studio_page = studio_page.replace("{{ARTICLES_ROWS}}", "\n".join(rows_html))
    studio_page = studio_page.replace("{{AVAILABLE_TOPICS_COUNT}}", str(proposal_stats["available_count"]))
    (DIST_DIR / "studio.html").write_text(studio_page, encoding="utf-8")

    print("✅ Build complete!")

if __name__ == "__main__":
    include_drafts = "--no-drafts" not in sys.argv
    build_site(include_drafts=include_drafts)
