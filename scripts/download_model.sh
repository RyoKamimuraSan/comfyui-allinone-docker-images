#!/bin/bash
# 引数: $1=出力ディレクトリ, $2=エントリ(ファイル名::URL または URLのみ)
entry="$2"
outdir="$1"

[ -z "$entry" ] && exit 0

if [[ "$entry" == *"::"* ]]; then
    # ファイル名::URL 形式
    filename="${entry%%::*}"
    url="${entry#*::}"
else
    # URLのみ形式
    filename=$(basename "$entry")
    url="$entry"
fi

filepath="$outdir/$filename"

# Civitai URL判定とトークン付与
if [[ "$url" == *"civitai.com"* ]]; then
    if [ -n "$CIVITAI_API_KEY" ]; then
        if [[ "$url" == *"?"* ]]; then
            url="${url}&token=${CIVITAI_API_KEY}"
        else
            url="${url}?token=${CIVITAI_API_KEY}"
        fi
    else
        echo "[WARN] CIVITAI_API_KEY not set. Civitai download may fail: $filename"
    fi
fi

# Hugging Face のゲート付きリポジトリ（Lightricks/LTX-2.5 など）用のトークン
hf_header=()
if [[ "$url" == *"huggingface.co"* ]] && [ -n "$HF_TOKEN" ]; then
    hf_header=(--header="Authorization: Bearer ${HF_TOKEN}")
fi

# 既にダウンロード済みならスキップ
if [ -f "$filepath" ]; then
    echo "[SKIP] Already exists: $filename"
    exit 0
fi

echo "[DOWNLOAD] $filename"

# HF_DOWNLOADER=hf のとき、Hugging Face の物は hf download（hf-xet の高速転送）で取る。
# 既定は aria2c。hf が無い・URL が resolve の形でない・失敗したときも aria2c に落ちる
hf_re='^https://huggingface\.co/([^/]+/[^/]+)/resolve/([^/]+)/([^?]+)'
if [ "${HF_DOWNLOADER:-aria2c}" = "hf" ] && command -v hf >/dev/null 2>&1 && [[ "$url" =~ $hf_re ]]; then
    hf_tmp="$outdir/.hf-tmp-$$-$RANDOM"
    if HF_XET_HIGH_PERFORMANCE=1 hf download "${BASH_REMATCH[1]}" "${BASH_REMATCH[3]}" \
            --revision "${BASH_REMATCH[2]}" --local-dir "$hf_tmp" >/dev/null \
        && mv "$hf_tmp/${BASH_REMATCH[3]}" "$filepath"; then
        rm -rf "$hf_tmp"
        echo "[OK] Downloaded (hf): $filename"
        exit 0
    fi
    rm -rf "$hf_tmp"
    echo "[WARN] hf download failed, falling back to aria2c: $filename"
fi

if aria2c -x16 -s16 -k1M \
    --connect-timeout=60 \
    --timeout=600 \
    --max-tries=3 \
    --retry-wait=10 \
    "${hf_header[@]}" \
    -d "$outdir" -o "$filename" "$url"; then
    echo "[OK] Downloaded: $filename"
else
    echo "[WARN] Failed to download: $filename"
fi
