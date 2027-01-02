# CLAUDE.md - ComfyUI All-in-One 開発ガイド

## プロジェクト概要

ComfyUI を Docker で簡単にデプロイするためのイメージ。Paperspace Notebooks での利用を主なターゲットとする。

## ディレクトリ構造

```
/
├── Dockerfile                    # メイン (wan2.2-14b-fp8)
├── Dockerfile.anima-wan22        # Anima 画像 + Wan2.2 I2V 動画
├── Dockerfile.minimax-h3         # Anima 画像 + MiniMax H3 動画
├── custom-nodes/                 # カスタムノードの一覧 (common.txt は全イメージ共通、<イメージ名>.txt は特有)
├── colab/                       # Google Colab 版 (*.ipynb は設定とモデル一覧、手順は launcher.py、client.py はクラウドから生成を送る、remote.py はクラウドから起動・切断、auth_setup.ipynb はその認証作り、gate/ はトンネルの鍵の確認)
├── archive/                     # ビルドしない旧イメージ (qwen-image-edit-2511, wan22-smooth-mix, ltx25 と その CI)
├── workflows/common/            # 全イメージに同梱するワークフロー (anima_t2i・upscale_rife_4k)
├── workflows/anima-wan22/       # anima-wan22 に同梱するワークフロー (起動時に user/default/workflows へコピー)
├── scripts/
│   ├── start.sh                  # ローカル Docker 用起動スクリプト
│   ├── start-paperspace.sh       # Paperspace 用起動スクリプト
│   ├── supervisord.conf          # ローカル用 (ComfyUI + JupyterLab)
│   ├── supervisord-paperspace.conf # Paperspace用 (ComfyUI + JupyterLab)
│   ├── download_model.sh         # 単一モデルダウンロード
│   ├── download_models.sh        # 複数モデルダウンロード (バックグラウンド)
│   ├── build_custom_nodes.sh     # ビルド時に custom-nodes/*.txt のノードを入れる
│   └── install_custom_nodes.sh   # 起動時に EXTRA_CUSTOM_NODE_URLS のノードを入れる
├── packet-ai/
│   ├── setup.sh                  # packet.ai 用（Docker イメージを指定できないので、GPU の中で同じ中身を組み立てる）
│   ├── dockerfile_env.py         # Dockerfile の ENV からモデルの一覧を読む（setup.sh が使う）
│   └── gate/                     # 公開ポートからの要求に鍵を求める ComfyUI 拡張（setup.sh が custom_nodes に置く）
└── README.md
```

## 重要な設計ポイント

### 1. Paperspace 起動シーケンス

**JupyterLab は即時起動が必須** - Paperspace はポート 8888 の応答を待つため。

`start-paperspace.sh` の起動順序:
1. `supervisord &` (バックグラウンド) → JupyterLab + ComfyUI 即時起動
2. Storage シンボリックリンク設定
3. カスタムノード追加インストール
4. モデルダウンロード (バックグラウンド)
5. `wait` で supervisord 終了待ち

### 2. supervisord 設定の同期

`supervisord.conf` と `supervisord-paperspace.conf` は**両方とも同じプログラムセクション**を持つ必要がある:
- `[program:comfyui]`
- `[program:jupyterlab]`

変更時は両ファイルを更新すること。

### 3. ログ出力

Docker 環境では stdout/stderr に出力:
```ini
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
```

### 4. ポート

| ポート | 用途 | Paperspace URL |
|--------|------|----------------|
| 6006 | ComfyUI | tensorboard-{id}.paperspacegradient.com |
| 8888 | JupyterLab | デフォルト URL |

## ビルド & テスト

```bash
# ビルド
docker build -t comfyui-allinone .

# ローカル実行
docker run --gpus all -p 6006:6006 -p 8888:8888 comfyui-allinone

# Paperspace モード実行
docker run --gpus all -p 6006:6006 -p 8888:8888 comfyui-allinone /app/start-paperspace.sh
```

## カスタムノード

一覧は `custom-nodes/` に置く。モデルに特有でないノードは `common.txt` に足し、全イメージで揃える。1つのイメージに特有の物だけ `<イメージ名>.txt` に書く。
`scripts/build_custom_nodes.sh` が clone・submodule（Impact-Pack など）・requirements を処理する（torch 系と pathlib は飛ばす）。

## 環境変数

| 変数 | 用途 |
|------|------|
| CIVITAI_API_KEY | Civitai からのモデルダウンロード認証 |
| CHECKPOINT_URLS | チェックポイントURL (ファイル名::URL 形式) |
| VAE_URLS | VAE URL |
| LORA_URLS | LoRA URL |
| EXTRA_CUSTOM_NODE_URLS | 追加カスタムノード Git URL |
| HF_TOKEN | Hugging Face のゲート付きリポジトリからのダウンロード認証 |
| LATENT_UPSCALE_URLS | 潜在アップスケーラー URL |
| COMFYUI_EXTRA_ARGS | ComfyUI 追加起動オプション (例: `--fp8_e4m3fn-unet --fp8_e4m3fn-text-enc`) |

## packet.ai

packet.ai は自前の Docker イメージを使えない。`packet-ai/setup.sh <イメージ名>` が、ノードの一覧（`custom-nodes/`）とモデルの一覧（`Dockerfile.<イメージ名>` の ENV）を読んで同じ中身を組み立てる。
- `scripts/` の補助スクリプト（`build_custom_nodes.sh`・`download_models.sh` など）をそのまま呼ぶ。引数や `/app` の前提を変えたら `setup.sh` も確かめる
- Dockerfile の `RUN` に足したイメージ特有の後始末（例: anima-wan22 の AlekPet）は `setup.sh` にも足す
- モデルの ENV は `ENV 名前="..."` の形を保つ（`dockerfile_env.py` が読む）
