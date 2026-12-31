#!/bin/bash
# packet.ai 用のセットアップ（Docker イメージの代わり）
#
# packet.ai は自前の Docker イメージを指定できないので、起動した GPU の中で
# イメージと同じ中身（ComfyUI・カスタムノード・モデル）を組み立てる。
# ノードの一覧は custom-nodes/、モデルの一覧は Dockerfile.<イメージ名> の ENV を読む（正本は1つ）。
#
# 使い方（Launch 画面の Custom script に貼る）:
#   curl -fsSL https://raw.githubusercontent.com/RyoKamimuraSan/comfyui-allinone-docker-images/main/packet-ai/setup.sh | bash -s -- anima-wan22
#   curl -fsSL https://raw.githubusercontent.com/RyoKamimuraSan/comfyui-allinone-docker-images/main/packet-ai/setup.sh | bash -s -- minimax-h3
#
# Custom script は 10 分で打ち切られるので、ここではリポジトリを取って本体を裏で動かし、すぐ返る。
# 進み具合: tail -f ~/.packet-logs/setup.log
#
# 変えられる環境変数（curl の行の前に export で書く）:
#   COMFYUI_PORT（既定 8188） COMFYUI_LISTEN（既定 0.0.0.0） COMFYUI_EXTRA_ARGS
#   CIVITAI_API_KEY HF_TOKEN EXTRA_CUSTOM_NODE_URLS
#   <種類>_URLS（Dockerfile の ENV と同じ名前。一覧を置き換える） EXTRA_<種類>_URLS（一覧に足す。例: EXTRA_LORA_URLS）
#   COMFY_TOKEN（公開 URL の鍵。無ければ ~/.packet-logs/comfy-token に作る） COMFY_AUTH=off（鍵を外す）
#   COMFY_TOKEN_SHA256（外の道具が決めた鍵の sha256。16 進 64 文字。鍵そのものを渡さずに、その鍵でも通す）
#   HF_DOWNLOADER（既定 hf。aria2c にすると Hugging Face も aria2c で取る）
#   SKIP_MODELS=1（モデルを取らない） ENABLE_JUPYTER=true（JupyterLab も 8888 で立てる）
#   TORCH_PACKAGES / TORCH_INDEX_URL（既定は packet.ai の公式レシピと同じ torch 2.11.0 + cu128）
set -euo pipefail

REPO_URL="${ALLINONE_REPO_URL:-https://github.com/RyoKamimuraSan/comfyui-allinone-docker-images}"
REPO_REF="${ALLINONE_REPO_REF:-main}"
REPO_DIR="${ALLINONE_DIR:-$HOME/comfyui-allinone-docker-images}"
LOG_DIR="${LOG_DIR:-$HOME/.packet-logs}"
APP=/app   # 補助スクリプト（scripts/）が /app を前提にしているので、イメージと同じ場所に置く

SUDO=""
[ "$(id -u)" -ne 0 ] && SUDO="sudo"

# 外の道具が決めた鍵の sha256。形が違えば、何も入れずに止める（鍵の無い ComfyUI を立てないため）
if [ -n "${COMFY_TOKEN_SHA256:-}" ] && ! [[ "$COMFY_TOKEN_SHA256" =~ ^[0-9a-fA-F]{64}$ ]]; then
    echo "[AUTH] ERROR: COMFY_TOKEN_SHA256 は 16 進 64 文字。セットアップを止めた" >&2
    exit 2
fi

usage() {
    echo "usage: setup.sh <anima-wan22|minimax-h3>" >&2
    exit 2
}

# ------------------------------------------------------------
# 入口: リポジトリを取り、本体（--run）を裏で動かす
# ------------------------------------------------------------
if [ "${1:-}" != "--run" ]; then
    IMAGE="${1:-}"
    [ -n "$IMAGE" ] || usage
    if ! command -v git >/dev/null 2>&1; then
        $SUDO apt-get update -qq && $SUDO apt-get install -y -qq git
    fi
    if [ ! -d "$REPO_DIR/.git" ]; then
        git clone --depth 1 --branch "$REPO_REF" "$REPO_URL" "$REPO_DIR"
    elif [ -z "${ALLINONE_NO_UPDATE:-}" ]; then
        git -C "$REPO_DIR" fetch --depth 1 origin "$REPO_REF" && git -C "$REPO_DIR" checkout -q FETCH_HEAD ||
            echo "[SETUP] WARNING: could not update $REPO_DIR, using the existing copy"
    fi
    [ -f "$REPO_DIR/Dockerfile.$IMAGE" ] || { echo "[SETUP] unknown image: $IMAGE" >&2; usage; }
    mkdir -p "$LOG_DIR"
    if pgrep -f "packet-ai/setup.sh --run" >/dev/null 2>&1; then
        echo "[SETUP] セットアップがもう動いている。進み具合: tail -f $LOG_DIR/setup.log"
        exit 0
    fi
    nohup setsid bash "$REPO_DIR/packet-ai/setup.sh" --run "$IMAGE" > "$LOG_DIR/setup.log" 2>&1 < /dev/null &
    echo "[SETUP] $IMAGE のセットアップを裏で始めました"
    echo "[SETUP] 進み具合: tail -f $LOG_DIR/setup.log"
    echo "[SETUP] 終わったら、ダッシュボードの Expose Port でポート ${COMFYUI_PORT:-8188}（HTTP）を公開"
    exit 0
fi

# ------------------------------------------------------------
# 本体
# ------------------------------------------------------------
IMAGE="${2:-}"
DOCKERFILE="$REPO_DIR/Dockerfile.$IMAGE"
[ -f "$DOCKERFILE" ] || usage

COMFYUI_PORT="${COMFYUI_PORT:-8188}"
COMFYUI_LISTEN="${COMFYUI_LISTEN:-0.0.0.0}"
TORCH_PACKAGES="${TORCH_PACKAGES:-torch==2.11.0 torchvision==0.26.0 torchaudio==2.11.0}"
TORCH_INDEX_URL="${TORCH_INDEX_URL:-https://download.pytorch.org/whl/cu128}"
export PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 DEBIAN_FRONTEND=noninteractive

step() { echo; echo "=== [$(date +%H:%M:%S)] $* ==="; }

# 保存先。永続ボリュームがあれば /workspace はそこへのリンク（packet.ai が起動時に作る）
WS=/workspace
[ -d "$WS" ] || WS="$HOME/workspace"
mkdir -p "$WS"
if ls -d /data/share* >/dev/null 2>&1; then
    echo "[STORAGE] 永続ボリュームあり: モデル・出力・ワークフローは $WS に残る"
else
    echo "[STORAGE] 永続ボリュームなし: $WS は GPU を終了すると消える（モデルは毎回取り直す）"
fi

step "1/6 システムパッケージ"
$SUDO apt-get update -qq
$SUDO apt-get install -y -qq --no-install-recommends \
    git curl aria2 ffmpeg fonts-noto-cjk libgl1 libglib2.0-0 libsm6 libxext6 libxrender1 \
    python3-venv python3-dev

step "2/6 ComfyUI"
$SUDO mkdir -p "$APP"
$SUDO chown "$(id -u):$(id -g)" "$APP"
if [ ! -f "$APP/main.py" ]; then
    git clone --depth 1 https://github.com/comfyanonymous/ComfyUI.git "$APP"
fi

# packet.ai のイメージは python がラッパーに差し替わっているので、本物を使う（公式レシピと同じ）
PY=python3
for cand in /usr/bin/python.real.3.12 /usr/bin/python3.12; do
    if [ -f "$cand" ] && [ ! -L "$cand" ]; then PY="$cand"; break; fi
done
echo "[PYTHON] $PY ($($PY --version 2>&1))"
if [ ! -f "$APP/venv/bin/activate" ]; then
    "$PY" -m venv "$APP/venv"
    case "$PY" in
        /usr/bin/python.real*)
            ln -sf "$PY" "$APP/venv/bin/python"
            ln -sf "$PY" "$APP/venv/bin/python3"
            ;;
    esac
fi
# shellcheck disable=SC1091
source "$APP/venv/bin/activate"

step "3/6 PyTorch と ComfyUI の依存"
# shellcheck disable=SC2086
pip install -q $TORCH_PACKAGES --index-url "$TORCH_INDEX_URL"
pip install -q -r "$APP/requirements.txt"

step "4/6 カスタムノード"
$SUDO install -m 755 "$REPO_DIR"/scripts/download_model.sh "$REPO_DIR"/scripts/download_models.sh \
    "$REPO_DIR"/scripts/install_custom_nodes.sh "$REPO_DIR"/scripts/build_custom_nodes.sh /usr/local/bin/
$SUDO install -m 644 "$REPO_DIR"/scripts/init-civicomfy-apikey.js /usr/local/bin/
lists=("$REPO_DIR/custom-nodes/common.txt")
[ -f "$REPO_DIR/custom-nodes/$IMAGE.txt" ] && lists+=("$REPO_DIR/custom-nodes/$IMAGE.txt")
mkdir -p "$APP/custom_nodes"
(cd "$APP/custom_nodes" && bash /usr/local/bin/build_custom_nodes.sh "${lists[@]}")
# Dockerfile.anima-wan22 の RUN と同じ後始末（AlekPet の ArgosTranslateNode を外し、翻訳の依存を足す）
if [ -d "$APP/custom_nodes/ComfyUI_Custom_Nodes_AlekPet" ]; then
    rm -rf "$APP/custom_nodes/ComfyUI_Custom_Nodes_AlekPet/ArgosTranslateNode"
    pip install -q googletrans-py deep-translator
fi
if [ -n "${EXTRA_CUSTOM_NODE_URLS:-}" ]; then
    /usr/local/bin/install_custom_nodes.sh "$EXTRA_CUSTOM_NODE_URLS"
fi

step "5/6 保存先とワークフロー"
# モデル・出力・ワークフローを保存先へ（start.sh の /workspace の扱いと同じ。モデルも足す）
link_to_ws() {   # $1=アプリ側のパス $2=保存先のパス
    mkdir -p "$2" "$(dirname "$1")"
    if [ -d "$1" ] && [ ! -L "$1" ]; then
        cp -rn "$1/." "$2/" 2>/dev/null || true
        rm -rf "$1"
    fi
    ln -sfn "$2" "$1"
    echo "[STORAGE] $1 -> $2"
}
link_to_ws "$APP/models" "$WS/models"
link_to_ws "$APP/output" "$WS/output"
link_to_ws "$APP/user/default/workflows" "$WS/workflow"
export HF_HOME="${HF_HOME:-$WS/.cache/huggingface}"   # BEN3・RMBG の重みも保存先に残す

mkdir -p "$APP/default-workflows/$IMAGE"
cp -r "$REPO_DIR/workflows/common/." "$APP/default-workflows/$IMAGE/"
[ -d "$REPO_DIR/workflows/$IMAGE" ] && cp -r "$REPO_DIR/workflows/$IMAGE/." "$APP/default-workflows/$IMAGE/"
cp -rn "$APP/default-workflows/." "$APP/user/default/workflows/" || true

if [ -n "${CIVITAI_API_KEY:-}" ] && [ -d "$APP/custom_nodes/Civicomfy/web/js" ]; then
    sed "s/__CIVITAI_API_KEY__/$CIVITAI_API_KEY/" /usr/local/bin/init-civicomfy-apikey.js \
        > "$APP/custom_nodes/Civicomfy/web/js/init-apikey.js"
fi

# モデルの一覧を Dockerfile の ENV から読む。先に export してあれば、そちらを使う
while IFS=$'\t' read -r name value; do
    if [ -z "${!name+x}" ]; then
        export "$name=$value"
    fi
    extra="EXTRA_$name"   # 一覧を置き換えずに足す（例: EXTRA_LORA_URLS）
    if [ -n "${!extra:-}" ]; then
        export "$name=${!name} ${!extra}"
    fi
done < <(python "$REPO_DIR/packet-ai/dockerfile_env.py" "$DOCKERFILE")

# Hugging Face の物は hf download（hf-xet の高速転送）で取る。civitai などは aria2c のまま
export HF_DOWNLOADER="${HF_DOWNLOADER:-hf}"

step "6/6 起動"
# 公開したポートは誰でも届くので、GPU の外からの要求には鍵を求める（COMFY_AUTH=off で外せる）
token_file="$LOG_DIR/comfy-token"
if [ "${COMFY_AUTH:-on}" = "off" ]; then
    rm -rf "$APP/custom_nodes/packet_gate"
    echo "[AUTH] WARNING: COMFY_AUTH=off。公開した URL は誰でも使える"
else
    # 指定の鍵は 16 文字以上の英数字（と - _）だけ受け取る。説明文の貼り間違いなどは使わず、作り直す
    if [[ "${COMFY_TOKEN:-}" =~ ^[A-Za-z0-9_-]{16,}$ ]]; then
        (umask 077 && printf '%s\n' "$COMFY_TOKEN" > "$token_file")
    elif [ -n "${COMFY_TOKEN:-}" ]; then
        echo "[AUTH] WARNING: COMFY_TOKEN が 16 文字以上の英数字（- _ 可）でないので使わない。鍵を新しく作る"
        : > "$token_file"
    fi
    if [ ! -s "$token_file" ]; then
        (umask 077 && python -c 'import secrets; print(secrets.token_urlsafe(32))' > "$token_file")
    fi
    chmod 600 "$token_file"
    rm -rf "$APP/custom_nodes/packet_gate"
    cp -r "$REPO_DIR/packet-ai/gate" "$APP/custom_nodes/packet_gate"
    echo "[AUTH] 鍵: $token_file（ブラウザは http://<公開URL>/?token=<鍵>、API は ヘッダ X-Comfy-Token）"
fi
cat > "$APP/run-comfyui.sh" <<EOF
#!/bin/bash
# setup.sh が作る。ComfyUI を動かし、落ちたら 10 秒後に上げ直す
cd $APP
source $APP/venv/bin/activate
export HF_HOME="$HF_HOME"
export COMFY_TOKEN_FILE="$token_file"
export COMFY_TOKEN_SHA256="${COMFY_TOKEN_SHA256:-}"
while true; do
    python main.py --listen $COMFYUI_LISTEN --port $COMFYUI_PORT ${COMFYUI_EXTRA_ARGS:-}
    echo "[COMFYUI] exited (\$?), restarting in 10s"
    sleep 10
done
EOF
chmod +x "$APP/run-comfyui.sh"
pkill -f "$APP/run-comfyui.sh" 2>/dev/null || true
pkill -f "main.py --listen .* --port $COMFYUI_PORT" 2>/dev/null || true
nohup setsid "$APP/run-comfyui.sh" > "$LOG_DIR/comfyui.log" 2>&1 < /dev/null &
echo "[COMFYUI] port $COMFYUI_PORT (log: $LOG_DIR/comfyui.log)"

# 鍵の仕組みが効いているかを確かめる。効いていなければ、開いたままにせず止める
if [ "${COMFY_AUTH:-on}" != "off" ]; then
    own_ip="$(hostname -I 2>/dev/null | awk '{print $1}')"
    [ -n "$own_ip" ] || own_ip="$(python -c "import socket; s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(('10.255.255.255', 1)); print(s.getsockname()[0])" 2>/dev/null || true)"
    code=000
    for _ in $(seq 1 60); do
        code="$(curl -s -o /dev/null -m 5 -w '%{http_code}' "http://${own_ip:-127.0.0.1}:$COMFYUI_PORT/" || true)"
        [ "$code" != "000" ] && break
        sleep 5
    done
    if [ -n "$own_ip" ] && [ "$code" = "403" ]; then
        echo "[AUTH] OK: 鍵の無い外からの要求は 403"
    else
        [ -n "$own_ip" ] || code="確かめられず（自分の IP が分からない）"
        pkill -f "$APP/run-comfyui.sh" 2>/dev/null || true
        pkill -f "main.py --listen .* --port $COMFYUI_PORT" 2>/dev/null || true
        echo "[AUTH] ERROR: 鍵の無い要求が $code を返した。ComfyUI を止めた（$LOG_DIR/comfyui.log を確認）"
        exit 1
    fi
fi

if [ "${ENABLE_JUPYTER:-false}" = "true" ]; then
    pip install -q jupyterlab
    # 公開したポートは誰でも届くので、トークン無しでは立てない
    token_file="$LOG_DIR/jupyter-token"
    if [ -z "${JUPYTER_TOKEN:-}" ]; then
        [ -s "$token_file" ] || (umask 077 && python -c 'import secrets; print(secrets.token_urlsafe(24))' > "$token_file")
        JUPYTER_TOKEN="$(cat "$token_file")"
    fi
    pkill -f "jupyter-lab" 2>/dev/null || true
    jupyter_root=()
    [ "$(id -u)" -eq 0 ] && jupyter_root=(--allow-root)
    JUPYTER_TOKEN="$JUPYTER_TOKEN" nohup setsid jupyter lab "${jupyter_root[@]}" --ip=0.0.0.0 --port=8888 --no-browser \
        --notebook-dir="$APP" > "$LOG_DIR/jupyter.log" 2>&1 < /dev/null &
    echo "[JUPYTER] port 8888 (token: JUPYTER_TOKEN、指定が無ければ $token_file)"
fi

if [ -n "${SKIP_MODELS:-}" ]; then
    echo "[MODELS] SKIP_MODELS: モデルは取らない"
else
    # RIFE（Frame-Interpolation 用。start.sh と同じ）
    mkdir -p "$APP/custom_nodes/ComfyUI-Frame-Interpolation/ckpts/rife"
    /usr/local/bin/download_model.sh "$APP/custom_nodes/ComfyUI-Frame-Interpolation/ckpts/rife" \
        "https://github.com/styler00dollar/VSGAN-tensorrt-docker/releases/download/models/rife49.pth"
    # 種類ごとに並べて取る（start-paperspace.sh と同じ対応）
    dl_pids=()
    dl() {
        mkdir -p "$APP/models/$1"
        /usr/local/bin/download_models.sh "$APP/models/$1" "${2:-}" &
        dl_pids+=("$!")
    }
    dl checkpoints "${CHECKPOINT_URLS:-}"
    dl vae "${VAE_URLS:-}"
    dl loras "${LORA_URLS:-}"
    dl controlnet "${CONTROLNET_URLS:-}"
    dl upscale_models "${UPSCALE_URLS:-}"
    dl clip "${CLIP_URLS:-}"
    dl clip_vision "${CLIP_VISION_URLS:-}"
    dl unet "${UNET_URLS:-}"
    dl text_encoders "${TEXT_ENCODER_URLS:-}"
    dl diffusion_models "${DIFFUSION_MODEL_URLS:-}"
    dl ultralytics/bbox "${ULTRALYTICS_BBOX_URLS:-}"
    dl latent_upscale_models "${LATENT_UPSCALE_URLS:-}"
    wait "${dl_pids[@]}"   # ComfyUI も子なので、ダウンロードだけを待つ
fi

step "完了"
echo "[SETUP] ComfyUI: ポート $COMFYUI_PORT。ダッシュボードの Expose Port（HTTP）で公開するか、"
echo "[SETUP]   ssh -p <port> -L $COMFYUI_PORT:localhost:$COMFYUI_PORT ubuntu@<host> で手元に引く"
echo "SETUP_COMPLETE"
