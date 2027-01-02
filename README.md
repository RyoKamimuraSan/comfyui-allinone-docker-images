# ComfyUI All-in-One Docker Image

A Docker image for easy ComfyUI deployment with automatic model downloading and JupyterLab integration.

## Features

- **Auto Model Download** - Models download automatically at startup via environment variables
- **JupyterLab Included** - For notebook workflows and file management
- **Pre-installed Custom Nodes** - Popular nodes ready to use out of the box
- **PyTorch 2.9.1 + CUDA 12.6** - Latest deep learning stack

## Tested Platforms

- Paperspace Notebooks
- RunPod
- packet.ai (setup script)
- Local Docker

**Docker Hub**: [ryokamimurasan](https://hub.docker.com/u/ryokamimurasan)

---

## Paperspace Notebooks

### Setup

| Setting | Value |
|---------|-------|
| Container Image | `ryokamimurasan/comfyui-wan22-14b-fp8-paperspace-nb` |
| Command | `/app/start-paperspace.sh` |

### Accessing Services

| Service | Port | URL Format |
|---------|------|------------|
| ComfyUI | 6006 | `https://tensorboard-{notebook-id}.paperspacegradient.com` |
| JupyterLab | 8888 | Default Paperspace URL |

**Example:**
- JupyterLab: `https://abc123.xyz456.paperspacegradient.com`
- ComfyUI: `https://tensorboard-abc123.xyz456.paperspacegradient.com`

### Keepalive Feature

Automatically enabled in Paperspace mode. Sends a beacon every 15 minutes to prevent idle shutdown.

### Storage Persistence

The following directories are automatically linked to `/storage` for persistence:

| Local Path | Linked To |
|------------|-----------|
| `/app/output` | `/storage/output` |
| `/app/user/default/workflows` | `/storage/workflow` |

---

## Google Colab

| Notebook | Model | GPU |
|---|---|---|
| [wan22.ipynb](https://colab.research.google.com/github/RyoKamimuraSan/comfyui-allinone-docker-images/blob/main/colab/wan22.ipynb) | Wan 2.2 I2V (~39GB) | G4, then A100 |
| [minimax_h3.ipynb](https://colab.research.google.com/github/RyoKamimuraSan/comfyui-allinone-docker-images/blob/main/colab/minimax_h3.ipynb) | MiniMax H3 (~54GB) | G4, then A100 |

Pick a GPU and run all cells to get a token-protected Cloudflare tunnel URL. Outputs and workflows are kept on Google Drive, in the folder set by the Colab secret `COMFY_DRIVE_FOLDER` (default `ComfyUI`).
Paid compute units are required: Colab's free tier does not allow working primarily through a web UI.

### Start and stop from the cloud

`colab/remote.py` (uses the official [google-colab-cli](https://github.com/googlecolab/google-colab-cli); Linux / macOS) starts and stops the runtime without a browser.

1. Once, create a credential with [auth_setup.ipynb](https://colab.research.google.com/github/RyoKamimuraSan/comfyui-allinone-docker-images/blob/main/colab/auth_setup.ipynb) and register it as the environment variable `COLAB_REFRESH_TOKEN`. It only covers operating Colab and seeing your email address.
2. Start, generate, stop:

```bash
uv run colab/remote.py start wan22        # G4, then A100. Writes ~/.config/comfy-colab/connection.json
python colab/client.py ~/.config/comfy-colab/connection.json run workflow_api.json --image in.png --out outputs
uv run colab/remote.py status             # runtimes and remaining compute units
uv run colab/remote.py stop
```

Google Drive is not mounted in this mode, so fetch the results with `--out`. Anything not fetched is lost when the runtime stops.

---

## RunPod

Tested and confirmed working on RunPod. Uses `/workspace` for storage persistence with the same features as Paperspace.

---

## packet.ai

packet.ai does not let you pick your own Docker image (GPUs boot from the operator's fixed image, and Docker does not run inside). Use `packet-ai/setup.sh` instead: it builds the same contents inside a running GPU. It reads the same node lists (`custom-nodes/`) and model lists (the ENV in `Dockerfile.<image>`) as the Docker images.

> Verified on a real GPU: anima-wan22 on an RTX PRO 6000 (torch 2.11.0+cu128) — setup, key check, Anima image and Wan2.2 i2v generation. minimax-h3 is not yet verified on a real GPU. Pasting the line into the dashboard's Terminal tab also works.

### Usage

Paste one line into **Custom script** in Launch GPU (or run it in the terminal of a running GPU).

```bash
# Anima image + Wan2.2 I2V
curl -fsSL https://raw.githubusercontent.com/RyoKamimuraSan/comfyui-allinone-docker-images/main/packet-ai/setup.sh | bash -s -- anima-wan22

# Anima image + MiniMax H3
curl -fsSL https://raw.githubusercontent.com/RyoKamimuraSan/comfyui-allinone-docker-images/main/packet-ai/setup.sh | bash -s -- minimax-h3
```

Setup runs in the background. Follow it with `tail -f ~/.packet-logs/setup.log`; it ends with a `SETUP_COMPLETE` line. The ComfyUI log is `~/.packet-logs/comfyui.log`.

### Access

ComfyUI listens on port **8188**.

- GPU card → **Exposed Services** → **Expose Port** (Port `8188`, Protocol `TCP`, Service Type `HTTP`). Requests from outside the GPU need a key (`cat ~/.packet-logs/comfy-token`). Open `http://<public URL>/?token=<key>` in a browser, or send the header `X-Comfy-Token: <key>` from API clients. The key is not in this repository; it is generated per GPU
- For private use, tunnel over SSH: `ssh -p <port> -L 8188:localhost:8188 ubuntu@<host>` → `http://localhost:8188`

### Storage and cost

| Persistent Storage at launch | Behavior |
|------|------|
| None | No extra charge. Everything is lost when the GPU is terminated; models download again next time |
| Volume | Models, outputs and workflows stay in `/workspace` (`models/`, `output/`, `workflow/`). The volume is billed until you delete it |

ComfyUI and its Python environment live in `/app` (local disk), so run the same line again after recreating a GPU (models that are still there are not downloaded again). A stopped GPU is still billed; terminate it when you are done.

### Settings

Put `export` lines before the `curl` line. Model URLs (`<TYPE>_URLS`), `CIVITAI_API_KEY`, `HF_TOKEN`, `EXTRA_CUSTOM_NODE_URLS` and `COMFYUI_EXTRA_ARGS` work as in "Environment Variables" below.

| Variable | Description | Default |
|------|------|------|
| `COMFYUI_PORT` | ComfyUI port | `8188` |
| `COMFY_TOKEN` | Key for the public URL. **Normally leave it unset** (one is generated per launch in `~/.packet-logs/comfy-token`). If set, 16+ alphanumerics (`-` `_` allowed); any other value is ignored and a key is generated | generated |
| `COMFY_TOKEN_SHA256` | sha256 (64 hex characters) of a key chosen by an external tool. That key is accepted without ever being sent to the GPU; the key generated on the GPU still works. Setup stops if the value is malformed | unset |
| `COMFY_AUTH` | `off` removes the key check (anyone can use the public URL) | `on` |
| `EXTRA_<TYPE>_URLS` | Adds to the default model list (e.g. `EXTRA_LORA_URLS`; `<TYPE>_URLS` replaces the list). Pass `CIVITAI_API_KEY` too for Civitai URLs | unset |
| `HF_DOWNLOADER` | How Hugging Face models are fetched: `hf` uses `hf download` (hf-xet high-performance transfer), `aria2c` is the previous behavior. Civitai and others always use aria2c | `hf` |
| `SKIP_MODELS` | `1` skips model downloads | unset |
| `ENABLE_JUPYTER` | `true` starts JupyterLab on 8888 (token from `JUPYTER_TOKEN`, otherwise created in `~/.packet-logs/jupyter-token`) | `false` |
| `TORCH_PACKAGES` / `TORCH_INDEX_URL` | PyTorch version and index | `torch==2.11.0` etc. / cu128 (same as packet.ai's official ComfyUI recipe) |

### Example: try Wan2.2 in fp16 (80GB+ VRAM)

On an RTX PRO 6000 (96GB) or similar, the fp16 Wan2.2 models (high and low, 28.6GB each) and text encoder (11.4GB) fit instead of fp8. Adding them with `EXTRA_` keeps the fp8 files, so both can be compared on the same GPU (about 69GB more to download).

```bash
export EXTRA_DIFFUSION_MODEL_URLS="\
wan2.2_i2v_high_noise_14B_fp16.safetensors::https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_i2v_high_noise_14B_fp16.safetensors \
wan2.2_i2v_low_noise_14B_fp16.safetensors::https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_i2v_low_noise_14B_fp16.safetensors"
export EXTRA_TEXT_ENCODER_URLS="umt5_xxl_fp16.safetensors::https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp16.safetensors"
curl -fsSL https://raw.githubusercontent.com/RyoKamimuraSan/comfyui-allinone-docker-images/main/packet-ai/setup.sh | bash -s -- anima-wan22
```

The bundled `wan22_i2v_H8L4.json` points at the fp8 file names; pick the fp16 files in the two diffusion model loaders and the text encoder loader. fp16 behavior and the quality difference are not verified yet.

---

## Local Docker

### Basic Usage

```bash
docker run --gpus all -p 6006:6006 -p 8888:8888 \
  ryokamimurasan/comfyui-wan22-14b-fp8-paperspace-nb
```

### With Volume Mounts (Recommended)

```bash
docker run --gpus all -p 6006:6006 -p 8888:8888 \
  -v $(pwd)/models:/app/models \
  -v $(pwd)/output:/app/output \
  ryokamimurasan/comfyui-wan22-14b-fp8-paperspace-nb
```

### Access

| Service | URL |
|---------|-----|
| ComfyUI | `http://localhost:6006` |
| JupyterLab | `http://localhost:8888` |

---

## Paperspace vs Local Docker

| Aspect | Paperspace | Local Docker |
|--------|------------|--------------|
| Command | `/app/start-paperspace.sh` | (default entrypoint) |
| Keepalive | Auto-enabled | Not needed |
| Storage | `/storage` auto-linked | Use `-v` volume mounts |
| Access | Via Paperspace proxy URLs | `localhost:port` |

---

## Available Images

> **Archived:** qwen-image-edit-2511, wan22-smooth-mix and ltx25 are moved to `archive/` and no longer built automatically (existing images on Docker Hub remain).

| Image | Use Case | Default Models |
|-------|----------|----------------|
| `ryokamimurasan/comfyui-wan22-14b-fp8-paperspace-nb` | Wan2.2 14B video generation | Wan2.2 Remix NSFW i2v 14b, wan 2.1 VAE, 4x-UltraSharp |
| `ryokamimurasan/comfyui-qwen-image-edit-2511-paperspace-nb` | Image editing with Qwen (archived) | Qwen Image Edit fp8, 2dn_animeV3, qwen_2.5_vl_7b |
| `ryokamimurasan/comfyui-wan22-smooth-mix-v2-paperspace-nb` | Wan2.2 smooth-mix video (archived) | smoothMixWan22 i2v models, LightX2V LoRA |
| `ryokamimurasan/comfyui-anima-wan22-paperspace-nb` | Anima image → Wan2.2 video | Anima aesthetic + turbo LoRA, Wan2.2 i2v 14B fp8, LightX2V 4step LoRA |
| `ryokamimurasan/comfyui-minimax-h3-paperspace-nb` | Anima image → MiniMax H3 video (with audio) | MiniMax H3 FL2VA pruned int8, Qwen3-VL-32B int8, turbo 4step LoRA, Anima |

### comfyui-wan22-14b-fp8-paperspace-nb (Default)

Optimized for Wan2.2 14B video generation:
- Wan2.2 Remix NSFW i2v 14b (high/low lighting)
- wan 2.1 VAE
- 4x-UltraSharp upscaler
- nsfw_wan_umt5-xxl_fp8_scaled text encoder

### comfyui-qwen-image-edit-2511-paperspace-nb

Optimized for Qwen-based image editing:
- qwen_image_edit_2511_fp8 lightning 8-steps
- 2dn_animeV3 checkpoint
- qwen_2.5_vl_7b_fp8 text encoder
- Ultralytics BBOX models for segmentation

**Note:** Requires `CIVITAI_API_KEY` for some models.

### comfyui-wan22-smooth-mix-v2-paperspace-nb

Optimized for smooth-mix video generation:
- smoothMixWan22 14B i2v (high/low versions)
- LightX2V step distill LoRA
- CLIP Vision model
- Both fp8 and bf16 text encoders

### comfyui-anima-wan22-paperspace-nb

For animating Anima images with Wan2.2 (A5000 24GB or larger recommended):
- Anima aesthetic v1.1 + Anima turbo LoRA v0.2 (image generation)
- qwen_3_06b_base text encoder, qwen_image VAE
- Wan2.2 i2v 14B fp8 (high/low noise)
- LightX2V 4step LoRA (high/low noise): Lightning V1 and Distill 1022
- umt5_xxl_fp8 text encoder, wan 2.1 VAE
- Custom nodes: a lighter set without Civicomfy, Impact-Pack, WanVideoWrapper, Easy-Use and comfy_mtb (Wan runs on the core nodes)
- Bundled workflows, copied to `workflows/anima-wan22/` at startup (existing files with the same name are kept)
  - `anima_t2i.json`: Anima aesthetic v1.1 (turbo LoRA included, bypassed)
  - `wan22_i2v_H8L4.json`: Wan2.2 I2V, High 8 / Low 4 steps (saves mp4 and lossless mkv)
  - `upscale_rife_4k.json`: RIFE x2 → 4x-UltraSharp → 2608x3840 → ProRes 422 HQ

### comfyui-minimax-h3-paperspace-nb

MiniMax H3 (first/last frame → video with audio) plus Anima for keyframes. A100 80GB recommended (models total about 55GB; on 48GB GPUs ComfyUI offloads):
- Diffusion: `minimax_h3_fl2va_pruned_int8_convrot` (20.97GB). If int8_convrot does not work, set `DIFFUSION_MODEL_URLS` to `minimax_h3_fl2va_pruned_fp8_scaled` instead
- Text encoder: `qwen3vl_32b_minimax_h3_int8_convrot` (27.1GB)
- VAE: `minimax_h3_video_vae_int8_convrot`, `minimax_h3_audio_vae_fp32`
- Turbo LoRA: `minimax_h3_fl2v_turbo_4step_v1.0_768p`
- Anima aesthetic v1.1 + turbo LoRA, 4x-UltraSharp
- Source: [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3). MiniMax H3 runs on ComfyUI core nodes
- Bundled workflows in `workflows/minimax-h3/`: `anima_t2i.json`, `upscale_rife_4k.json`


---

## Configuration

### Environment Variables

| Variable | Description | Format |
|----------|-------------|--------|
| `CIVITAI_API_KEY` | Civitai API key for model downloads and Civicomfy | API key string |
| `CHECKPOINT_URLS` | Checkpoint models | `filename::URL` (space-separated) |
| `VAE_URLS` | VAE models | `filename::URL` |
| `LORA_URLS` | LoRA models | `filename::URL` |
| `CONTROLNET_URLS` | ControlNet models | `filename::URL` |
| `UPSCALE_URLS` | Upscale models | `filename::URL` |
| `CLIP_URLS` | CLIP models | `filename::URL` |
| `CLIP_VISION_URLS` | CLIP Vision models | `filename::URL` |
| `TEXT_ENCODER_URLS` | Text encoders | `filename::URL` |
| `DIFFUSION_MODEL_URLS` | Diffusion models | `filename::URL` |
| `UNET_URLS` | UNet models | `filename::URL` |
| `ULTRALYTICS_BBOX_URLS` | Ultralytics BBOX models | `filename::URL` |
| `HF_TOKEN` | Hugging Face token for gated repos | token string |
| `LATENT_UPSCALE_URLS` | Latent upscale models | `filename::URL` |
| `EXTRA_CUSTOM_NODE_URLS` | Additional custom nodes | Git URLs (space-separated) |

### Example

```bash
docker run --gpus all -p 6006:6006 \
  -e CIVITAI_API_KEY=your_api_key \
  -e LORA_URLS="style.safetensors::https://example.com/style.safetensors" \
  ryokamimurasan/comfyui-wan22-14b-fp8-paperspace-nb
```

### Civitai API Key

Setting `CIVITAI_API_KEY` enables:
1. **Model Downloads** - Authentication for downloading from Civitai URLs
2. **Civicomfy Integration** - API key is automatically injected into Civicomfy settings

---

## Pre-installed Custom Nodes

Custom node lists live in `custom-nodes/` and are installed at build time by `scripts/build_custom_nodes.sh` (one Git URL per line, `#` starts a comment).

- `custom-nodes/common.txt`: shared by every active image
- `custom-nodes/<image>.txt`: nodes specific to one image (`wan22-14b-fp8.txt`, `anima-wan22.txt`)

To add a node to every image, add one line to `common.txt`. `torch` / `torchaudio` / `torchvision` / `pathlib` in a node's `requirements.txt` are skipped so the base image's CUDA build is kept.

### Common (all active images)

| Group | Nodes |
|-------|-------|
| Base | ComfyUI-Manager, ComfyUI-VideoHelperSuite, rgthree-comfy, ComfyUI-KJNodes, ComfyUI-Custom-Scripts, ComfyUI-Frame-Interpolation |
| Matting | ComfyUI-BEN3 (default for video), ComfyUI-RMBG (BiRefNet etc.) |
| Editing | ComfyUI-FFmpeg (MoonHugo), ComfyUI-Sequencer, comfyui_MediaForge, ComfyUI-Darkroom, ComfyUI-AudioBatch |

System `ffmpeg` and Noto CJK fonts are installed in every active image.

### Image-specific

| Image | Nodes |
|-------|-------|
| `comfyui-wan22-14b-fp8-paperspace-nb` | ComfyUI-WanVideoWrapper, Civicomfy, ComfyUI-Impact-Pack, ComfyUI-Easy-Use, comfy_mtb |
| `comfyui-anima-wan22-paperspace-nb` | ComfyUI_Custom_Nodes_AlekPet (ArgosTranslateNode removed; Google Translate uses the unofficial `googletrans`, no API key) |
| `comfyui-minimax-h3-paperspace-nb` | none (common only; MiniMax H3 uses core nodes) |

BEN3 / RMBG weights are downloaded from Hugging Face on first use. Archived images keep their own node lists in their Dockerfiles.

---

## Building from Source

```bash
# Main image
docker build -t comfyui-allinone .

# Qwen Image Edit image (archived)
docker build -f archive/Dockerfile.qwen-image-edit-2511 -t comfyui-qwen-image-edit-2511 .

# Wan22 Smooth Mix image (archived)
docker build -f archive/Dockerfile.wan22-smooth-mix -t comfyui-wan22-smooth-mix .

# Anima + Wan22 image
docker build -f Dockerfile.anima-wan22 -t comfyui-anima-wan22 .

# MiniMax H3 image
docker build -f Dockerfile.minimax-h3 -t comfyui-minimax-h3 .

```

---

## License

MIT
