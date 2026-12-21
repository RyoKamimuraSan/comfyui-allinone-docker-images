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

## RunPod

RunPod での動作を確認済み。`/workspace` でストレージが永続化され、Paperspace と同様の機能が使えます。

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

> **アーカイブ:** qwen-image-edit-2511 と wan22-smooth-mix は `archive/` に移し、自動ビルドを止めています（Docker Hub の既存イメージは残ります）。

| イメージ | 用途 | デフォルトモデル |
|----------|------|------------------|
| `ryokamimurasan/comfyui-wan22-14b-fp8-paperspace-nb` | Wan2.2 14B 動画生成 | Wan2.2 Remix NSFW i2v 14b, wan 2.1 VAE, 4x-UltraSharp |
| `ryokamimurasan/comfyui-qwen-image-edit-2511-paperspace-nb` | Qwen による画像編集（アーカイブ） | Qwen Image Edit fp8, 2dn_animeV3, qwen_2.5_vl_7b |
| `ryokamimurasan/comfyui-wan22-smooth-mix-v2-paperspace-nb` | Wan2.2 smooth-mix 動画（アーカイブ） | smoothMixWan22 i2v モデル, LightX2V LoRA |
| `ryokamimurasan/comfyui-anima-wan22-paperspace-nb` | Anima 画像 → Wan2.2 動画 | Anima (aesthetic / turbo), Wan2.2 i2v 14B fp8, LightX2V 4step LoRA |
| `ryokamimurasan/comfyui-minimax-h3-paperspace-nb` | Anima 画像 → MiniMax H3 動画（音付き） | MiniMax H3 FL2VA pruned int8, Qwen3-VL-32B int8, turbo 4step LoRA, Anima |
| `ryokamimurasan/comfyui-ltx25-paperspace-nb` | Anima 画像 → LTX 2.5 動画（音付き） | LTX 2.5 22B distilled int8, Gemma4-12B int8, 空間アップスケーラー x2, Anima |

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

### comfyui-ltx25-paperspace-nb

LTX 2.5（文字・画像 → 音付き動画）と Anima。40GB / 48GB 向けの構成：
- 拡散モデル：`ltx-2.5-22b-distilled-transformer-comfy-int8-convrot`（21.50GB）
- テキストエンコーダー：`gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot`（15.37GB）
- VAE：`ltx-2.5-video-vae-bf16`、`ltx-2.5-audio-vae-bf16`、デコードで VRAM が足りないとき用の軽量版 `ltx-2.5-video-vae-conv-bf16`
- 潜在アップスケーラー：`ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0`（2段階パイプライン用。品質を上げるときは `DIFFUSION_MODEL_URLS` で本体を `ltx-2.5-22b-dev-transformer-comfy-int8-convrot` に替える）
- Anima aesthetic v1.1 + turbo LoRA、4x-UltraSharp
- **`HF_TOKEN` が必要**：[Lightricks/LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5) はゲート付き。Hugging Face で規約に同意し、読み取りトークンを `HF_TOKEN` に入れる
- カスタムノード：ComfyUI-LTXVideo。LTX-2.5 の例のワークフローを `workflows/ltx25/examples/` に配置

```

### Civitai API キー

`CIVITAI_API_KEY` を設定すると以下が有効になります：
1. **モデルダウンロード** - Civitai URL からのダウンロード時の認証
2. **Civicomfy 連携** - API キーが Civicomfy の設定に自動注入

---

## プリインストール済みカスタムノード

カスタムノードの一覧は `custom-nodes/` に置き、ビルド時に `scripts/build_custom_nodes.sh` で入れます（1行に Git の URL を1つ。`#` から後はコメント）。

- `custom-nodes/common.txt`：動いている全イメージ共通
- `custom-nodes/<イメージ名>.txt`：1つのイメージに特有のノード（`wan22-14b-fp8.txt`・`anima-wan22.txt`・`ltx25.txt`）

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
| `comfyui-ltx25-paperspace-nb` | ComfyUI-LTXVideo |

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

# LTX 2.5 イメージ
docker build -f Dockerfile.ltx25 -t comfyui-ltx25 .
```

---

## ライセンス

MIT
