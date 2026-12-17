#!/bin/sh
# Optional. Only stage a verified Linux AppImage locally. No login or screen sharing.
set -eu
cd "$(dirname "$0")"
test "$(uname -s)-$(uname -m)" = Linux-x86_64 || { echo '仅适用于 Linux x86_64。' >&2; exit 1; }
name=Freefall-0.11.1-x86_64.AppImage
url=https://github.com/colonelpanic8/freefall/releases/download/v0.11.1/$name
# https://api.github.com/repos/colonelpanic8/freefall/releases/tags/v0.11.1
sha=ac21f69b1f0c8dac5e5c707b1f56ece4ed571b58c32c7fce80b379030739c925
if [ "${1:-}" = --path ]; then
    exec 3>&1 1>&2
fi
check_digest() {
    printf '%s  %s\n' "$sha" "$1" | sha256sum --check -
}
if [ -f "$name" ]; then
    check_digest "$name"
else
    tmp=$(mktemp "./.freefall-download.XXXXXX")
    trap 'rm -f "$tmp"' EXIT
    curl --disable --fail --location --proto '=https' --proto-redir '=https' --connect-timeout 10 --max-time 180 --output "$tmp" "$url"
    check_digest "$tmp"
    chmod 755 "$tmp"
    mv -n "$tmp" "$name"
    check_digest "$name"
fi
chmod u+x "$name"
if [ "${1:-}" = --path ]; then
    printf '%s/%s\n' "$PWD" "$name" >&3
    exit 0
fi
printf '已校验，尚未启动。\n离线叠加层测试\n  ./%s --mode linux --demo --no-wake-word\n控制栏\n  ./%s --mode linux --bar --no-mic --no-wake-word\n' "$name" "$name"
