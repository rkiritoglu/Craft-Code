#!/usr/bin/env bash
# Craft&Code — One-command GitHub Pages Deployment Script
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

MSG="${1:-Site güncellemesi ($(date '+%Y-%m-%d %H:%M'))}"

echo "🔨 Yerel site derleniyor..."
if [ -x ".venv/bin/python3" ]; then
    .venv/bin/python3 build.py
else
    python3 build.py
fi

COMMITTED=0
if [ -n "$(git status --porcelain)" ]; then
    echo "📦 Değişiklikler hazırlanıyor..."
    git add -A
    git commit -m "$MSG"
    COMMITTED=1
fi

UNPUSHED="$(git rev-list --count @{u}..HEAD 2>/dev/null || echo 1)"
if [ "$COMMITTED" -eq 0 ] && [ "$UNPUSHED" -eq 0 ]; then
    echo "✅ Canlı site zaten güncel; gönderilecek yeni değişiklik yok."
    exit 0
fi

BRANCH="$(git branch --show-current)"
if [ -z "$BRANCH" ]; then
    BRANCH="main"
fi

scrub_secrets() {
    sed -E 's#(https?://[^:/@]+):[^@]+@#\1:***@#'
}

echo "☁️ GitHub'a gönderiliyor (${BRANCH})..."
if PUSH_OUT="$(git push origin "HEAD:${BRANCH}" 2>&1)"; then
    printf '%s\n' "$PUSH_OUT" | scrub_secrets
else
    echo "🔄 Uzak dal güncel değil; rebase ile eşitlenip tekrar deneniyor..."
    git pull --rebase --autostash origin "${BRANCH}" 2>&1 | scrub_secrets
    PUSH_OUT="$(git push origin "HEAD:${BRANCH}" 2>&1)"
    printf '%s\n' "$PUSH_OUT" | scrub_secrets
fi

echo ""
echo "🚀 Değişiklikler GitHub'a gönderildi!"
echo "🌐 Canlı Site (~1 dk içinde güncellenir): https://rkiritoglu.github.io/Craft-Code/"
echo "⚙️ İş Akışı Durumu: https://github.com/rkiritoglu/Craft-Code/actions"
