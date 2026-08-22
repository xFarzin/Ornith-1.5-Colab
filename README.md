# ORNITH-1.5:9B — One-Click Google Colab API

Run **Ornith-1.5:9B** on a Google Colab T4 with Ollama, Google Drive persistence, an OpenAI-compatible API, and a Cloudflare Quick Tunnel.

## ✨ Features

- NVIDIA T4 GPU support
- Persistent Ollama model on Google Drive
- Persistent API key
- Ollama inference server
- OpenAI-compatible `/v1` endpoints
- Cloudflare Quick Tunnel HTTPS endpoint
- Local and public authentication checks
- Automatic model warm-up
- Real public chat-completion test
- Compact TUI that redraws one clean dashboard instead of flooding Colab with logs
- Detailed service logs kept separately for troubleshooting

## 🚀 Quick start

1. Open Google Colab.
2. Select **Runtime → Change runtime type → T4 GPU**.
3. Upload/run `ornith_colab_api_tui.py`.
4. Authorize Google Drive on the first run.
5. Wait for the final `ORNITH API IS READY` screen.

The script automatically handles the required setup.

## 🖥️ TUI

Instead of printing hundreds of lines, the script continuously redraws a compact status dashboard:

```text
╭──────────────────────────────────────────────────────────────────╮
│                    ORNITH • ONE CLICK API SETUP                  │
│           Colab T4 • Ollama • OpenAI API • Cloudflare            │
╰──────────────────────────────────────────────────────────────────╯

  ✓  01  GPU                       READY
  ✓  02  Google Drive              READY
  ✓  03  Persistent API key        READY
  ✓  04  zstd                      READY
  ✓  05  Ollama                    READY
  ✓  06  Ollama server             READY
  ✓  07  Ornith model              READY
  ✓  08  GPU warm-up               READY
  ✓  09  Local OpenAI API          READY
  ✓  10  Cloudflare tunnel         READY
  ●  11  Public API verification   WORKING
  ·  12  Save API information      WAITING
```

States are:

- `✓ READY` — completed
- `● WORKING` — currently running
- `· WAITING` — not started yet

## 🌐 API

After startup, the script prints a public URL similar to:

```text
https://example.trycloudflare.com
```

OpenAI-compatible base URL:

```text
https://example.trycloudflare.com/v1
```

Endpoints:

```text
GET  /health
GET  /v1/models
POST /v1/chat/completions
POST /v1/completions
```

Authenticated endpoints require:

```http
Authorization: Bearer YOUR_API_KEY
```

## 🐍 OpenAI Python SDK

```bash
pip install openai
```

```python
from openai import OpenAI

client = OpenAI(
    base_url="https://YOUR-CLOUDFLARE-URL/v1",
    api_key="YOUR_API_KEY"
)

response = client.chat.completions.create(
    model="ornith-1.5:9b",
    messages=[
        {"role": "user", "content": "Hello!"}
    ],
    stream=False
)

print(response.choices[0].message.content)
```

Replace `YOUR-CLOUDFLARE-URL` and `YOUR_API_KEY` with the values printed by Colab.

## 🧪 cURL

```bash
curl https://YOUR-CLOUDFLARE-URL/v1/chat/completions \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "ornith-1.5:9b",
    "messages": [
      {
        "role": "user",
        "content": "Hello!"
      }
    ],
    "stream": false
  }'
```

## 🧩 OpenCode

Example provider configuration:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "model": "ornith/ornith-1.5:9b",
  "provider": {
    "ornith": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "Ornith 1.5 9B",
      "options": {
        "baseURL": "https://YOUR-CLOUDFLARE-URL/v1",
        "apiKey": "YOUR_API_KEY"
      },
      "models": {
        "ornith-1.5:9b": {
          "name": "Ornith 1.5 9B"
        }
      }
    }
  }
}
```

Then select:

```text
ornith/ornith-1.5:9b
```

## 🧠 Claude Code

This project exposes an **OpenAI-compatible** API.

Claude Code normally expects an **Anthropic-compatible** interface, so direct compatibility is not guaranteed. An Anthropic-compatible gateway/proxy may be required.

## 💾 Persistence

Persistent data is stored in Google Drive:

```text
/content/drive/MyDrive/ornith_colab/
├── ollama_models/
├── api_key.txt
└── api_info.json
```

| Component | Persistent? |
|---|---:|
| Ollama model | ✅ |
| API key | ✅ |
| API information | ✅ |
| Ollama binary | ❌ |
| FastAPI server | ❌ |
| Cloudflare URL | ❌ |
| Colab runtime | ❌ |

The model can therefore survive Colab runtime resets as long as the Google Drive files remain available.

## 🔑 API key security

The API key is created once and reused on later runs.

Do **not** commit secrets to GitHub.

Recommended `.gitignore`:

```gitignore
api_key.txt
api_info.json
*.log
.env
.venv/
venv/
__pycache__/
*.py[cod]
```

If the key is ever exposed publicly, treat it as compromised and regenerate/replace it.

## ☁️ Cloudflare Quick Tunnel

The public endpoint is created with a Cloudflare Quick Tunnel:

```text
127.0.0.1:8000
        ↓
Cloudflare Tunnel
        ↓
https://something.trycloudflare.com
```

Important:

- The URL is temporary.
- A new Colab runtime may generate a different URL.
- The API only exists while the Colab runtime and tunnel are alive.
- Quick Tunnels are intended for experimentation/development, not production hosting.
- Do not treat the temporary URL as a permanent API domain.

## 🛠️ Troubleshooting

Detailed logs are written to:

```text
/content/ollama.log
/content/ornith_api.log
/content/cloudflared.log
```

### Public API verification fails

Check:

```text
/content/ornith_api.log
/content/cloudflared.log
```

The script tests local authentication before starting the public tunnel, making it easier to distinguish a local API problem from a Cloudflare problem.

### Port 8000 is already in use

The script attempts to clean up an old API server and free TCP port `8000` before starting a new one. This is useful when rerunning the same Colab cell.

### API returns 401

The script performs a local authentication test before Cloudflare.

If an old server is still alive with an old environment/API key, rerun the cell so the current version can clean up the previous API process.

### Cloudflare DNS is not ready

A new Quick Tunnel hostname can take a short time to become resolvable. The script waits for DNS readiness before testing the public API.

### Model download is slow

The first run may take a while because the model must be downloaded.

Afterward it is stored under:

```text
/content/drive/MyDrive/ornith_colab/ollama_models
```

## ⚙️ Configuration

The main settings are near the top of the Python file:

```python
MODEL = "ornith-1.5:9b"

DRIVE_ROOT = "/content/drive/MyDrive/ornith_colab"

OLLAMA_HOST = "127.0.0.1:11434"

API_HOST = "127.0.0.1"
API_PORT = 8000
```

## 🧱 Architecture

```text
Google Colab T4
      │
      ├── Google Drive
      │     ├── Ollama model
      │     └── Persistent API key
      │
      ├── Ollama :11434
      │     └── Ornith-1.5:9B
      │
      ├── FastAPI :8000
      │     └── OpenAI-compatible /v1
      │
      └── cloudflared
            └── Public HTTPS URL
```

The FastAPI layer authenticates requests and forwards OpenAI-compatible requests to Ollama.

## ✅ Startup checks

The setup runs through these stages:

```text
1. GPU
2. Google Drive
3. Persistent API key
4. zstd
5. Ollama
6. Ollama server
7. Ornith model
8. GPU warm-up
9. Local OpenAI API
10. Cloudflare tunnel
11. Public API verification
12. Save API information
```

The final success screen means the stack has passed the important local/public checks, including a real public chat request.

## 📁 Recommended repository

```text
.
├── ornith_colab_api_tui.py
└── README.md
```

## ⚠️ Production note

This project is a convenient **Colab deployment wrapper**, not a production inference platform.

For production use, consider:

- a persistent VM/server
- a permanent domain
- a named Cloudflare Tunnel
- proper TLS/domain management
- rate limiting
- monitoring
- stronger secret management
- concurrency/resource limits
- a persistent service manager

## 📜 License

Do we need?

```text
Theres nothing that can prevent you for using this...
```

if that matches your intended distribution.

---

**Google Colab T4 → Ollama → Ornith-1.5:9B → OpenAI-compatible API → Cloudflare**
