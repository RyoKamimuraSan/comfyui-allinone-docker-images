#!/bin/bash
# ビルド時にカスタムノードを入れる
# 使い方: build_custom_nodes.sh <一覧ファイル>...（今のディレクトリ = custom_nodes に入れる）
# 一覧ファイルは1行に Git の URL を1つ。# から後はコメント。.gitmodules があれば submodule も取る
# 依存は各ノードの requirements.txt から入れる。torch 系はベースイメージの物を使うので除く
# （上書きで CUDA 版が崩れないように）。pathlib は Python 3 の標準と衝突する古いバックポートなので除く
set -euo pipefail

for list in "$@"; do
    while IFS= read -r line || [ -n "$line" ]; do
        url="$(printf '%s' "${line%%#*}" | tr -d '[:space:]')"
        [ -z "$url" ] && continue
        name="$(basename "$url" .git)"
        if [ -d "$name" ]; then
            echo "[NODES] skip (already installed): $name"
            continue
        fi
        echo "[NODES] clone: $url"
        git clone --depth 1 "$url" "$name"
        if [ -f "$name/.gitmodules" ]; then
            (cd "$name" && git submodule update --init --depth 1)
        fi
        rm -rf "./$name/.git"
    done < "$list"
done

for dir in */; do
    if [ -f "$dir/requirements.txt" ]; then
        echo "[NODES] requirements: $dir"
        grep -vE '^\s*(torch|torchaudio|torchvision|pathlib)\s*([<>=!~].*)?$' "$dir/requirements.txt" > /tmp/req.txt || true
        pip install -r /tmp/req.txt || echo "[NODES] WARNING: requirements failed for $dir"
    fi
done
rm -f /tmp/req.txt
find /opt/conda/lib/python*/site-packages -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
