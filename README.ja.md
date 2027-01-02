# ComfyUI All-in-One Docker Image

ComfyUI を簡単にデプロイできる Docker イメージ。モデルの自動ダウンロードと JupyterLab を統合しています。

## 特徴

- **モデル自動ダウンロード** - 環境変数で指定したモデルが起動時に自動ダウンロード
- **JupyterLab 統合** - ノートブック作業やファイル管理に対応
- **カスタムノード プリインストール** - 人気のノードがすぐに使える
- **PyTorch 2.9.1 + CUDA 12.6** - 最新のディープラーニング環境

## 動作確認済みプラットフォーム

- Paperspace Notebooks
- RunPod
- packet.ai（セットアップスクリプト）
- ローカル Docker

**Docker Hub**: [ryokamimurasan](https://hub.docker.com/u/ryokamimurasan)

---

## Paperspace Notebooks

### セットアップ

| 設定項目 | 値 |
|----------|-----|
| Container Image | `ryokamimurasan/comfyui-wan22-14b-fp8-paperspace-nb` |
| Command | `/app/start-paperspace.sh` |

### サービスへのアクセス

| サービス | ポート | URL形式 |
|----------|--------|---------|
| ComfyUI | 6006 | `https://tensorboard-{notebook-id}.paperspacegradient.com` |
| JupyterLab | 8888 | デフォルトの Paperspace URL |

**例:**
- JupyterLab: `https://abc123.xyz456.paperspacegradient.com`
- ComfyUI: `https://tensorboard-abc123.xyz456.paperspacegradient.com`

### キープアライブ機能

Paperspace モードでは自動的に有効化されます。15分ごとにビーコンを送信してアイドルシャットダウンを防止します。

### ストレージ永続化

以下のディレクトリが `/storage` に自動リンクされ永続化されます：

| ローカルパス | リンク先 |
|--------------|----------|
| `/app/output` | `/storage/output` |
| `/app/user/default/workflows` | `/storage/workflow` |

---

## Google Colab

| ノートブック | モデル | 目安の GPU |
|---|---|---|
| [wan22.ipynb](https://colab.research.google.com/github/RyoKamimuraSan/comfyui-allinone-docker-images/blob/main/colab/wan22.ipynb) | Wan 2.2 I2V（約39GB） | G4、次に A100 |
| [minimax_h3.ipynb](https://colab.research.google.com/github/RyoKamimuraSan/comfyui-allinone-docker-images/blob/main/colab/minimax_h3.ipynb) | MiniMax H3（約54GB） | G4、次に A100 |

GPU を選んで「すべてのセルを実行」すると、鍵つきの Cloudflare トンネルの URL が出ます。出力とワークフローは Google ドライブに残ります。保存先は Colab のシークレット `COMFY_DRIVE_FOLDER`（マイドライブの中のパス。無ければ `ComfyUI`）で変えられます。
Colab の無料枠では Web UI を主に使うことが認められていないため、有料のコンピューティング ユニットが必要です。

### クラウドの Claude などから起動・切断する

`colab/remote.py`（公式の [google-colab-cli](https://github.com/googlecolab/google-colab-cli) を使う。Linux / macOS）で、ブラウザを開かずに起動・切断できます。

1. 最初の1回だけ、[auth_setup.ipynb](https://colab.research.google.com/github/RyoKamimuraSan/comfyui-allinone-docker-images/blob/main/colab/auth_setup.ipynb) で認証を作り、環境変数 `COLAB_REFRESH_TOKEN` に登録します。許可するのは Colab の操作とメールアドレスの確認だけです
2. 起動・生成・切断

```bash
uv run colab/remote.py start wan22        # G4、空きが無ければ A100。接続先を ~/.config/comfy-colab/connection.json に書く
python colab/client.py ~/.config/comfy-colab/connection.json run workflow_api.json --image in.png --out outputs
uv run colab/remote.py status             # 動いているランタイムとユニットの残高
uv run colab/remote.py stop
```

この使い方では Google ドライブに繋がないので、生成物は `--out` で受け取ります。切断すると、受け取っていない物は消えます。

---

## RunPod

RunPod での動作を確認済み。`/workspace` でストレージが永続化され、Paperspace と同様の機能が使えます。

---

## packet.ai

packet.ai は自前の Docker イメージを指定できません（GPU は運営の固定イメージで立ち、中で Docker も動きません）。代わりに、起動した GPU の中でイメージと同じ中身を組み立てる `packet-ai/setup.sh` を使います。ノードの一覧（`custom-nodes/`）とモデルの一覧（`Dockerfile.<イメージ名>` の ENV）は Docker イメージと同じ物を読みます。

> 実機での確認：anima-wan22 は RTX PRO 6000（torch 2.11.0+cu128）で、導入・鍵・Anima の画像・Wan2.2 i2v の生成まで通っています。minimax-h3 は実機では未確認です。準備は管理画面の Terminal タブに貼っても動きます。

### 使い方

Launch GPU の **Custom script** に1行貼ります（起動済みの GPU なら、ターミナルで同じ行を流す）。

```bash
# Anima 画像 + Wan2.2 I2V
curl -fsSL https://raw.githubusercontent.com/RyoKamimuraSan/comfyui-allinone-docker-images/main/packet-ai/setup.sh | bash -s -- anima-wan22

# Anima 画像 + MiniMax H3
curl -fsSL https://raw.githubusercontent.com/RyoKamimuraSan/comfyui-allinone-docker-images/main/packet-ai/setup.sh | bash -s -- minimax-h3
```

セットアップは裏で進みます。進み具合は `tail -f ~/.packet-logs/setup.log`、終わりは `SETUP_COMPLETE` の行。ComfyUI のログは `~/.packet-logs/comfyui.log`。

### アクセス

ComfyUI はポート **8188** で待ちます。

- ダッシュボードの GPU カード → **Exposed Services** → **Expose Port**（Port `8188`・Protocol `TCP`・Service Type `HTTP`）。GPU の外からの要求には鍵が要ります（鍵は `cat ~/.packet-logs/comfy-token`）。ブラウザは `http://<公開URL>/?token=<鍵>` で開き、API は ヘッダ `X-Comfy-Token: <鍵>` を付けます。鍵はリポジトリには無く、GPU ごとに作ります
- 自分だけで使うなら SSH で引く：`ssh -p <port> -L 8188:localhost:8188 ubuntu@<host>` → `http://localhost:8188`

### ストレージと料金

| 起動時の Persistent Storage | 動き |
|------|------|
| なし | 追加料金なし。GPU を終了すると全部消え、次回はモデルも取り直す |
| ボリュームあり | モデル・出力・ワークフローが `/workspace`（`models/`・`output/`・`workflow/`）に残る。ボリュームは削除するまで課金 |

ComfyUI 本体と Python の環境は `/app`（ローカルディスク）に置くので、GPU を作り直したら同じ1行をもう一度流します（モデルが残っていれば取り直しません）。GPU は「停止」でも課金が続くので、使い終わったら終了（terminate）します。

### 設定

`curl` の行の前に `export` で書きます。モデルの URL（`<種類>_URLS`）・`CIVITAI_API_KEY`・`HF_TOKEN`・`EXTRA_CUSTOM_NODE_URLS`・`COMFYUI_EXTRA_ARGS` は下の「環境変数」と同じです。

| 変数 | 説明 | 既定 |
|------|------|------|
| `COMFYUI_PORT` | ComfyUI のポート | `8188` |
| `COMFY_TOKEN` | 公開 URL の鍵。**ふつうは指定しない**（起動ごとに作り `~/.packet-logs/comfy-token` に置く）。指定するなら 16 文字以上の英数字（`-` `_` 可）。合わない値は使わず、作り直す | 自動で作る |
| `COMFY_TOKEN_SHA256` | 外の道具が決めた鍵の sha256（16 進 64 文字）。鍵そのものを GPU に渡さずに、その鍵でも通す。GPU の中で作る鍵も今までどおり使える。形が違えばセットアップを止める | なし |
| `COMFY_AUTH` | `off` で鍵を外す（公開 URL が誰でも使えるようになる） | `on` |
| `EXTRA_<種類>_URLS` | 既定のモデルの一覧に足す（例: `EXTRA_LORA_URLS`。`<種類>_URLS` は一覧を置き換える）。Civitai の URL は `CIVITAI_API_KEY` も渡す | なし |
| `HF_DOWNLOADER` | Hugging Face のモデルの取り方。`hf` は `hf download`（hf-xet の高速転送）、`aria2c` は従来どおり。Civitai などは常に aria2c | `hf` |
| `SKIP_MODELS` | `1` でモデルを取らない | なし |
| `ENABLE_JUPYTER` | `true` で JupyterLab を 8888 に立てる（トークンは `JUPYTER_TOKEN`、無ければ `~/.packet-logs/jupyter-token` に作る） | `false` |
| `TORCH_PACKAGES` / `TORCH_INDEX_URL` | PyTorch の版と取得元 | `torch==2.11.0` ほか / cu128（packet.ai の公式 ComfyUI レシピと同じ） |

### 例: Wan2.2 を fp16 で試す（VRAM 80GB 以上）

RTX PRO 6000（96GB）などでは、fp8 の代わりに fp16 の Wan2.2（high・low 各 28.6GB）とテキストエンコーダー（11.4GB）が載ります。`EXTRA_` で足すと fp8 も残るので、同じ GPU で比べられます（追加で約 69GB 取ります）。

```bash
export EXTRA_DIFFUSION_MODEL_URLS="\
wan2.2_i2v_high_noise_14B_fp16.safetensors::https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_i2v_high_noise_14B_fp16.safetensors \
wan2.2_i2v_low_noise_14B_fp16.safetensors::https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_i2v_low_noise_14B_fp16.safetensors"
export EXTRA_TEXT_ENCODER_URLS="umt5_xxl_fp16.safetensors::https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp16.safetensors"
curl -fsSL https://raw.githubusercontent.com/RyoKamimuraSan/comfyui-allinone-docker-images/main/packet-ai/setup.sh | bash -s -- anima-wan22
```

同梱の `wan22_i2v_H8L4.json` は fp8 のファイル名を指しているので、拡散モデル2つとテキストエンコーダーの読み込みノードで fp16 のファイルを選び直します。fp16 での動作と画質の差は未確認です。

---

## ローカル Docker

### 基本的な使い方

```bash
docker run --gpus all -p 6006:6006 -p 8888:8888 \
  ryokamimurasan/comfyui-wan22-14b-fp8-paperspace-nb
```

### ボリュームマウント（推奨）

```bash
docker run --gpus all -p 6006:6006 -p 8888:8888 \
  -v $(pwd)/models:/app/models \
  -v $(pwd)/output:/app/output \
  ryokamimurasan/comfyui-wan22-14b-fp8-paperspace-nb
```

### アクセス

| サービス | URL |
|----------|-----|
| ComfyUI | `http://localhost:6006` |
| JupyterLab | `http://localhost:8888` |

---

## Paperspace vs ローカル Docker

| 項目 | Paperspace | ローカル Docker |
|------|------------|-----------------|
| コマンド | `/app/start-paperspace.sh` | (デフォルト entrypoint) |
| キープアライブ | 自動有効 | 不要 |
| ストレージ | `/storage` 自動リンク | `-v` でボリュームマウント |
| アクセス | Paperspace プロキシ URL 経由 | `localhost:port` |

---

## 利用可能なイメージ

> **アーカイブ:** qwen-image-edit-2511・wan22-smooth-mix・ltx25 は `archive/` に移し、自動ビルドを止めています（Docker Hub の既存イメージは残ります）。

| イメージ | 用途 | デフォルトモデル |
|----------|------|------------------|
| `ryokamimurasan/comfyui-wan22-14b-fp8-paperspace-nb` | Wan2.2 14B 動画生成 | Wan2.2 Remix NSFW i2v 14b, wan 2.1 VAE, 4x-UltraSharp |
| `ryokamimurasan/comfyui-qwen-image-edit-2511-paperspace-nb` | Qwen による画像編集（アーカイブ） | Qwen Image Edit fp8, 2dn_animeV3, qwen_2.5_vl_7b |
| `ryokamimurasan/comfyui-wan22-smooth-mix-v2-paperspace-nb` | Wan2.2 smooth-mix 動画（アーカイブ） | smoothMixWan22 i2v モデル, LightX2V LoRA |
| `ryokamimurasan/comfyui-anima-wan22-paperspace-nb` | Anima 画像 → Wan2.2 動画 | Anima (aesthetic / turbo), Wan2.2 i2v 14B fp8, LightX2V 4step LoRA |
| `ryokamimurasan/comfyui-minimax-h3-paperspace-nb` | Anima 画像 → MiniMax H3 動画（音付き） | MiniMax H3 FL2VA pruned int8, Qwen3-VL-32B int8, turbo 4step LoRA, Anima |

### comfyui-wan22-14b-fp8-paperspace-nb（デフォルト）

Wan2.2 14B 動画生成に最適化：
- Wan2.2 Remix NSFW i2v 14b (high/low lighting)
- wan 2.1 VAE
- 4x-UltraSharp アップスケーラー
- nsfw_wan_umt5-xxl_fp8_scaled テキストエンコーダー

### comfyui-qwen-image-edit-2511-paperspace-nb

Qwen ベースの画像編集に最適化：
- qwen_image_edit_2511_fp8 lightning 8-steps
- 2dn_animeV3 チェックポイント
- qwen_2.5_vl_7b_fp8 テキストエンコーダー
- Ultralytics BBOX セグメンテーションモデル

**注意:** 一部のモデルには `CIVITAI_API_KEY` が必要です。

### comfyui-wan22-smooth-mix-v2-paperspace-nb

smooth-mix 動画生成に最適化：
- smoothMixWan22 14B i2v (high/low バージョン)
- LightX2V step distill LoRA
- CLIP Vision モデル
- fp8 と bf16 両方のテキストエンコーダー

### comfyui-anima-wan22-paperspace-nb

Anima で描いた絵を Wan2.2 で動かす流れ向け（A5000 24GB 以上を推奨）：
- Anima aesthetic v1.1 + Anima turbo LoRA v0.2（画像生成）
- qwen_3_06b_base テキストエンコーダー、qwen_image VAE
- Wan2.2 i2v 14B fp8 (high/low noise)
- LightX2V 4step LoRA (high/low noise)
- umt5_xxl_fp8 テキストエンコーダー、wan 2.1 VAE
- 同梱ワークフロー（起動時に `workflows/anima-wan22/` へ配置。同名のファイルがあれば上書きしない）
  - `anima_t2i.json`: Anima aesthetic v1.1（turbo LoRA はバイパスで同梱）
  - `wan22_i2v_H8L4.json`: Wan2.2 I2V、High 8 / Low 4 ステップ（mp4 と可逆 mkv を保存）
  - `upscale_rife_4k.json`: RIFE x2 → 4x-UltraSharp → 2608x3840 → ProRes 422 HQ

### comfyui-minimax-h3-paperspace-nb

MiniMax H3（最初と最後の絵 → 音付き動画）と、キーフレーム用の Anima。A100 80GB を推奨（モデルは合計約 55GB。48GB の GPU では ComfyUI が逃がしながら動かす）：
- 拡散モデル：`minimax_h3_fl2va_pruned_int8_convrot`（20.97GB）。int8_convrot が動かないときは `DIFFUSION_MODEL_URLS` で `minimax_h3_fl2va_pruned_fp8_scaled` に替える
- テキストエンコーダー：`qwen3vl_32b_minimax_h3_int8_convrot`（27.1GB）
- VAE：`minimax_h3_video_vae_int8_convrot`、`minimax_h3_audio_vae_fp32`
- 高速化 LoRA：`minimax_h3_fl2v_turbo_4step_v1.0_768p`
- Anima aesthetic v1.1 + turbo LoRA、4x-UltraSharp
- 取得元：[Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3)。MiniMax H3 は ComfyUI 本体のノードで動く
- 同梱ワークフロー（`workflows/minimax-h3/`）：`anima_t2i.json`、`upscale_rife_4k.json`


```

### Civitai API キー

`CIVITAI_API_KEY` を設定すると以下が有効になります：
1. **モデルダウンロード** - Civitai URL からのダウンロード時の認証
2. **Civicomfy 連携** - API キーが Civicomfy の設定に自動注入

---

## プリインストール済みカスタムノード

カスタムノードの一覧は `custom-nodes/` に置き、ビルド時に `scripts/build_custom_nodes.sh` で入れます（1行に Git の URL を1つ。`#` から後はコメント）。

- `custom-nodes/common.txt`：動いている全イメージ共通
- `custom-nodes/<イメージ名>.txt`：1つのイメージに特有のノード（`wan22-14b-fp8.txt`・`anima-wan22.txt`）

全イメージに足すときは `common.txt` に1行足すだけ。ノードの `requirements.txt` にある `torch`・`torchaudio`・`torchvision`・`pathlib` は、ベースイメージの CUDA 版を崩さないよう飛ばします。

### 共通（動いている全イメージ）

| まとまり | ノード |
|----------|--------|
| 土台 | ComfyUI-Manager, ComfyUI-VideoHelperSuite, rgthree-comfy, ComfyUI-KJNodes, ComfyUI-Custom-Scripts, ComfyUI-Frame-Interpolation |
| 切り抜き | ComfyUI-BEN3（動画の標準）, ComfyUI-RMBG（BiRefNet など） |
| 編集 | ComfyUI-FFmpeg（MoonHugo）, ComfyUI-Sequencer, comfyui_MediaForge, ComfyUI-Darkroom, ComfyUI-AudioBatch |

システムの `ffmpeg` と Noto CJK フォントも全イメージに入れてあります。

### イメージに特有

| イメージ | ノード |
|----------|--------|
| `comfyui-wan22-14b-fp8-paperspace-nb` | ComfyUI-WanVideoWrapper, Civicomfy, ComfyUI-Impact-Pack, ComfyUI-Easy-Use, comfy_mtb |
| `comfyui-anima-wan22-paperspace-nb` | ComfyUI_Custom_Nodes_AlekPet（ArgosTranslateNode は外す。Google 翻訳は非公式の `googletrans` で API キー不要） |
| `comfyui-minimax-h3-paperspace-nb` | なし（共通のみ。MiniMax H3 は本体のノード） |

BEN3・RMBG の重みは初回使用時に Hugging Face から取得します。アーカイブのイメージは、各 Dockerfile にノードの一覧を持ったままです。

---

## ソースからビルド

```bash
# メインイメージ
docker build -t comfyui-allinone .

# Qwen Image Edit イメージ（アーカイブ）
docker build -f archive/Dockerfile.qwen-image-edit-2511 -t comfyui-qwen-image-edit-2511 .

# Wan22 Smooth Mix イメージ（アーカイブ）
docker build -f archive/Dockerfile.wan22-smooth-mix -t comfyui-wan22-smooth-mix .

# Anima + Wan22 イメージ
docker build -f Dockerfile.anima-wan22 -t comfyui-anima-wan22 .

# MiniMax H3 イメージ
docker build -f Dockerfile.minimax-h3 -t comfyui-minimax-h3 .

```

---

## ライセンス

MIT
