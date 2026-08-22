# ============================================================

# ORNITH-1.5:9B — ONE CLICK COLAB API

# ============================================================

# Google Colab T4 + Google Drive + Ollama + Cloudflare Tunnel

#

# FIXED VERSION

#

# Fixes:

#   - Kills old API server before starting a new one

#   - Prevents stale API key problem

#   - Local API authentication test BEFORE Cloudflare

#   - Better Cloudflare DNS warm-up

#   - Verifies public API with same API key

#   - Persistent model on Google Drive

#   - Persistent API key on Google Drive

#   - OpenAI-compatible endpoints

#   - Real public chat test

#

# ============================================================

import os

import sys

import time

import re

import json

import secrets

import subprocess

import signal

import socket

from pathlib import Path

import requests

import builtins

# ============================================================
# COMPACT TUI
# ============================================================
# Keep the Colab cell clean: legacy print() calls are suppressed and
# replaced by a single live dashboard. Detailed logs remain in files.

_REAL_PRINT = builtins.print

class CompactTUI:
    def __init__(self):
        self.current = 0
        self.done_steps = set()
        self.labels = [
            "GPU", "Google Drive", "Persistent API key", "zstd",
            "Ollama", "Ollama server", "Ornith model", "GPU warm-up",
            "Local OpenAI API", "Cloudflare tunnel",
            "Public API verification", "Save API information",
        ]

    def _clear(self):
        try:
            from IPython.display import clear_output
            clear_output(wait=True)
        except Exception:
            _REAL_PRINT("\033[2J\033[H", end="")

    def render(self, subtitle=""):
        self._clear()
        width = 66
        _REAL_PRINT("╭" + "─" * width + "╮")
        _REAL_PRINT("│" + " ORNITH • ONE CLICK API SETUP ".center(width) + "│")
        _REAL_PRINT("│" + " Colab T4  •  Ollama  •  OpenAI API  •  Cloudflare ".center(width) + "│")
        _REAL_PRINT("╰" + "─" * width + "╯")
        _REAL_PRINT("")
        for i, label in enumerate(self.labels, 1):
            if i in self.done_steps:
                icon, state = "✓", "READY"
            elif i == self.current:
                icon, state = "●", "WORKING"
            else:
                icon, state = "·", "WAITING"
            _REAL_PRINT(f"  {icon}  {i:02d}  {label:<27} {state}")
        if subtitle:
            _REAL_PRINT("")
            _REAL_PRINT("  " + subtitle)

    def start(self, number, detail=""):
        if self.current and self.current < number:
            self.done_steps.add(self.current)
        self.current = number
        self.render(detail)

    def fail(self, detail=""):
        self.render("✗ " + detail)

    def final(self, public_url, base_url, model, gpu):
        self.done_steps = set(range(1, 13))
        self.current = 0
        self._clear()
        width = 66
        _REAL_PRINT("╭" + "─" * width + "╮")
        _REAL_PRINT("│" + " ✓ ORNITH API IS READY ".center(width) + "│")
        _REAL_PRINT("╰" + "─" * width + "╯")
        _REAL_PRINT("")
        _REAL_PRINT(f"  Model       : {model}")
        _REAL_PRINT(f"  GPU         : {gpu}")
        _REAL_PRINT(f"  Public URL  : {public_url}")
        _REAL_PRINT(f"  OpenAI URL  : {base_url}")
        _REAL_PRINT("")
        _REAL_PRINT("  ✓ GPU       ✓ Drive       ✓ Model       ✓ Ollama")
        _REAL_PRINT("  ✓ Local API ✓ Cloudflare  ✓ Public API  ✓ Chat test")
        _REAL_PRINT("")

TUI = CompactTUI()

def quiet_print(*args, **kwargs):
    return None

builtins.print = quiet_print



# ============================================================

# CONFIG

# ============================================================

MODEL = "ornith-1.5:9b"

DRIVE_ROOT = "/content/drive/MyDrive/ornith_colab"

MODEL_DIR = f"{DRIVE_ROOT}/ollama_models"

API_INFO_FILE = f"{DRIVE_ROOT}/api_info.json"

API_KEY_FILE = f"{DRIVE_ROOT}/api_key.txt"

OLLAMA_BIN = "/usr/local/bin/ollama"

OLLAMA_HOST = "127.0.0.1:11434"

OLLAMA_URL = "http://127.0.0.1:11434"

API_HOST = "127.0.0.1"

API_PORT = 8000

LOCAL_API_URL = f"http://127.0.0.1:{API_PORT}"

CLOUDFLARED = "/content/cloudflared"

API_SERVER_FILE = "/content/ornith_api_server.py"

API_LOG_FILE = "/content/ornith_api.log"

OLLAMA_LOG_FILE = "/content/ollama.log"

CLOUDFLARE_LOG_FILE = "/content/cloudflared.log"

API_PID_FILE = "/content/ornith_api.pid"

TUNNEL_PID_FILE = "/content/cloudflared.pid"



# ============================================================

# HELPERS

# ============================================================

def section(title):
    match = re.search(r"(\d+)\/12", title)
    number = int(match.group(1)) if match else 0
    if number:
        TUI.start(number, title.split(" - ", 1)[-1].strip())

def run(command, check=True, capture_output=False, env=None):

    return subprocess.run(

        command,

        check=check,

        capture_output=capture_output,

        text=True,

        env=env

    )



def kill_pid_file(path):

    """

    Kill process stored in PID file.

    """

    if not os.path.exists(path):

        return

    try:

        with open(path, "r") as f:

            pid = int(f.read().strip())

        print(f"Stopping old process PID {pid}...")

        try:

            os.kill(pid, signal.SIGTERM)

        except ProcessLookupError:

            pass

        time.sleep(2)

        try:

            os.kill(pid, 0)

            os.kill(pid, signal.SIGKILL)

        except ProcessLookupError:

            pass

        except PermissionError:

            pass

    except Exception as e:

        print("Could not stop PID file process:", e)

    try:

        os.remove(path)

    except Exception:

        pass



def kill_port(port):

    """

    Kill whatever is listening on a specific TCP port.

    This is important in Colab because an old uvicorn process

    can survive between cell executions.

    """

    print(f"Checking TCP port {port}...")

    result = subprocess.run(

        [

            "bash",

            "-lc",

            f"fuser -k {port}/tcp 2>/dev/null || true"

        ],

        capture_output=True,

        text=True

    )

    time.sleep(2)



def wait_http(url, timeout=60, expected_status=200):

    """

    Wait until URL returns expected HTTP status.

    """

    start = time.time()

    while time.time() - start < timeout:

        try:

            r = requests.get(

                url,

                timeout=3

            )

            if r.status_code == expected_status:

                return True

        except Exception:

            pass

        time.sleep(1)

    return False



def write_pid(path, pid):

    with open(path, "w") as f:

        f.write(str(pid))



# ============================================================

# 1/12 — GPU

# ============================================================

section("1/12 - CHECKING GPU")

gpu = subprocess.run(

    [

        "bash",

        "-lc",

        "nvidia-smi --query-gpu=name,memory.total "

        "--format=csv,noheader"

    ],

    capture_output=True,

    text=True

)

if gpu.returncode == 0:

    GPU_INFO = gpu.stdout.strip()

    print("GPU:")

    print(GPU_INFO)

else:

    GPU_INFO = "No NVIDIA GPU detected"

    print("WARNING:")

    print(GPU_INFO)



# ============================================================

# 2/12 — GOOGLE DRIVE

# ============================================================

section("2/12 - MOUNTING GOOGLE DRIVE")

from google.colab import drive

drive.mount(

    "/content/drive",

    force_remount=False

)

os.makedirs(

    MODEL_DIR,

    exist_ok=True

)

print("Drive mounted.")

print()

print("Model directory:")

print(MODEL_DIR)



# ============================================================

# 3/12 — PERSISTENT API KEY

# ============================================================

section("3/12 - CHECKING PERSISTENT API KEY")

if os.path.exists(API_KEY_FILE):

    with open(API_KEY_FILE, "r") as f:

        API_KEY = f.read().strip()

    if not API_KEY:

        raise RuntimeError(

            "API key file exists but is empty."

        )

    print("Existing API key found.")

    print()

    print("Using the SAME API key as previous runs.")

else:

    API_KEY = (

        "ornith-"

        + secrets.token_urlsafe(32)

    )

    with open(API_KEY_FILE, "w") as f:

        f.write(API_KEY)

    try:

        os.chmod(API_KEY_FILE, 0o600)

    except Exception:

        pass

    print("New API key created.")

    print()

    print("This key will be reused on future runs.")

print()

print("API key length:", len(API_KEY))



# ============================================================

# 4/12 — ZSTD

# ============================================================

section("4/12 - CHECKING ZSTD")

zstd_check = subprocess.run(

    [

        "bash",

        "-lc",

        "which zstd"

    ],

    capture_output=True,

    text=True

)

if zstd_check.returncode != 0:

    print("Installing zstd...")

    subprocess.run(

        [

            "apt-get",

            "update",

            "-qq"

        ],

        check=True

    )

    subprocess.run(

        [

            "apt-get",

            "install",

            "-y",

            "-qq",

            "zstd"

        ],

        check=True

    )

    print("zstd installed.")

else:

    print("zstd already installed.")



# ============================================================

# 5/12 — OLLAMA

# ============================================================

section("5/12 - CHECKING OLLAMA")

ollama_ok = False

if os.path.exists(OLLAMA_BIN):

    test = subprocess.run(

        [

            OLLAMA_BIN,

            "--version"

        ],

        capture_output=True,

        text=True

    )

    if test.returncode == 0:

        ollama_ok = True

        print("Ollama already installed:")

        print(

            test.stdout.strip()

        )



if not ollama_ok:

    print("Installing Ollama...")

    subprocess.run(

        [

            "rm",

            "-rf",

            "/usr/local/lib/ollama"

        ],

        check=False

    )

    subprocess.run(

        [

            "rm",

            "-f",

            OLLAMA_BIN

        ],

        check=False

    )

    install_cmd = """

curl -fL --retry 5 \\

https://ollama.com/download/ollama-linux-amd64.tar.zst \\

| tar --zstd -x -C /usr/local

"""

    result = subprocess.run(

        install_cmd,

        shell=True,

        executable="/bin/bash"

    )

    if result.returncode != 0:

        raise RuntimeError(

            "Ollama installation failed."

        )

    if not os.path.exists(OLLAMA_BIN):

        found = subprocess.run(

            [

                "bash",

                "-lc",

                "find /usr/local -type f -name ollama "

                "2>/dev/null | head -1"

            ],

            capture_output=True,

            text=True

        ).stdout.strip()

        if found:

            subprocess.run(

                [

                    "cp",

                    found,

                    OLLAMA_BIN

                ],

                check=True

            )

        else:

            raise RuntimeError(

                "Ollama binary not found."

            )

    subprocess.run(

        [

            "chmod",

            "+x",

            OLLAMA_BIN

        ],

        check=True

    )

    version = subprocess.run(

        [

            OLLAMA_BIN,

            "--version"

        ],

        capture_output=True,

        text=True,

        check=True

    )

    print("Ollama installed:")

    print(

        version.stdout.strip()

    )



# ============================================================

# 6/12 — START OLLAMA

# ============================================================

section("6/12 - STARTING OLLAMA")

os.environ["OLLAMA_MODELS"] = MODEL_DIR

os.environ["OLLAMA_HOST"] = OLLAMA_HOST

print("OLLAMA_MODELS:")

print(MODEL_DIR)

already_running = False

try:

    r = requests.get(

        f"{OLLAMA_URL}/api/tags",

        timeout=3

    )

    if r.status_code == 200:

        already_running = True

except Exception:

    pass



if already_running:

    print()

    print("Ollama is already running.")

else:

    print()

    print("Starting Ollama server...")

    subprocess.run(

        "pkill -x ollama || true",

        shell=True

    )

    time.sleep(2)

    ollama_log = open(

        OLLAMA_LOG_FILE,

        "w"

    )

    ollama_process = subprocess.Popen(

        [

            OLLAMA_BIN,

            "serve"

        ],

        stdout=ollama_log,

        stderr=subprocess.STDOUT,

        env=os.environ.copy()

    )

    ready = False

    for i in range(60):

        try:

            r = requests.get(

                f"{OLLAMA_URL}/api/tags",

                timeout=2

            )

            if r.status_code == 200:

                ready = True

                break

        except Exception:

            pass

        time.sleep(1)

    if not ready:

        print()

        if os.path.exists(OLLAMA_LOG_FILE):

            with open(

                OLLAMA_LOG_FILE,

                "r"

            ) as f:

                print(f.read()[-10000:])

        raise RuntimeError(

            "Ollama failed to start."

        )

    print("Ollama started successfully.")



# ============================================================

# 7/12 — MODEL

# ============================================================

section("7/12 - CHECKING ORNITH MODEL")



def get_models():

    r = requests.get(

        f"{OLLAMA_URL}/api/tags",

        timeout=10

    )

    r.raise_for_status()

    return r.json().get(

        "models",

        []

    )



models = get_models()

model_found = any(

    m.get("name") == MODEL

    for m in models

)



if model_found:

    print("Model already exists:")

    print(MODEL)

    print()

    print("Skipping download.")

else:

    print("Model not found.")

    print()

    print("Downloading:")

    print(MODEL)

    print()

    print("This happens only once.")

    pull = subprocess.Popen(

        [

            OLLAMA_BIN,

            "pull",

            MODEL

        ],

        stdout=subprocess.PIPE,

        stderr=subprocess.STDOUT,

        text=True,

        bufsize=1,

        env=os.environ.copy()

    )

    for line in pull.stdout:

        print(line, end="")

    return_code = pull.wait()

    if return_code != 0:

        raise RuntimeError(

            "Model download failed."

        )

    print()

    print("Model downloaded successfully.")



# Verify

models = get_models()

if not any(

    m.get("name") == MODEL

    for m in models

):

    raise RuntimeError(

        "Model is not visible after download."

    )



# ============================================================

# 8/12 — WARM UP

# ============================================================

section("8/12 - LOADING ORNITH INTO GPU")

print(

    "Starting a small test request..."

)

print(

    "First load may take some time."

)

warmup_payload = {

    "model": MODEL,

    "messages": [

        {

            "role": "user",

            "content": "Reply with exactly: ORNITH ONLINE"

        }

    ],

    "stream": False,

    "options": {

        "num_ctx": 4096

    }

}



try:

    warmup = requests.post(

        f"{OLLAMA_URL}/api/chat",

        json=warmup_payload,

        timeout=600

    )

    warmup.raise_for_status()

    warmup_json = warmup.json()

    print()

    print("Model response:")

    print(

        warmup_json

        .get("message", {})

        .get("content", "")

    )

except Exception as e:

    print("Warm-up failed:")

    print(e)

    print()

    if os.path.exists(OLLAMA_LOG_FILE):

        with open(

            OLLAMA_LOG_FILE,

            "r"

        ) as f:

            print(

                f.read()[-10000:]

            )

    raise



print()

print("Ollama process status:")

subprocess.run(

    [

        OLLAMA_BIN,

        "ps"

    ],

    check=False

)



# ============================================================

# 9/12 — OPENAI COMPATIBLE API

# ============================================================

section("9/12 - CREATING OPENAI COMPATIBLE API")

print("Installing FastAPI / Uvicorn...")

subprocess.run(

    [

        sys.executable,

        "-m",

        "pip",

        "install",

        "-q",

        "fastapi",

        "uvicorn",

        "requests"

    ],

    check=True

)



# ------------------------------------------------------------

# VERY IMPORTANT FIX:

# Stop old API server before creating a new one.

# ------------------------------------------------------------

print()

print("Cleaning previous API server...")

kill_pid_file(API_PID_FILE)

kill_port(API_PORT)

time.sleep(2)



# ------------------------------------------------------------

# Pass SAME persistent API key to server

# ------------------------------------------------------------

os.environ["ORNITH_API_KEY"] = API_KEY



# ============================================================

# API SERVER CODE

# ============================================================

server_code = r'''

from fastapi import FastAPI, Request, HTTPException

from fastapi.responses import JSONResponse

import requests

import os

import time

app = FastAPI(

    title="Ornith-1.5 9B API",

    version="1.1"

)

API_KEY = os.environ["ORNITH_API_KEY"]

OLLAMA_URL = "http://127.0.0.1:11434"

MODEL = "ornith-1.5:9b"



def authenticate(request: Request):

    authorization = request.headers.get(

        "Authorization",

        ""

    )

    expected = f"Bearer {API_KEY}"

    if authorization != expected:

        raise HTTPException(

            status_code=401,

            detail="Invalid API key"

        )



@app.get("/")

async def root():

    return {

        "status": "online",

        "model": MODEL,

        "provider": "Ollama",

        "format": "OpenAI-compatible",

        "api_version": "1.1"

    }



@app.get("/health")

async def health():

    return {

        "status": "ok",

        "model": MODEL

    }



@app.get("/v1/models")

async def models(request: Request):

    authenticate(request)

    return {

        "object": "list",

        "data": [

            {

                "id": MODEL,

                "object": "model",

                "created": int(time.time()),

                "owned_by": "ornith"

            }

        ]

    }



@app.post("/v1/chat/completions")

async def chat_completions(request: Request):

    authenticate(request)

    data = await request.json()

    data["model"] = MODEL

    # Quick Cloudflare tunnels do not support SSE.

    # For reliable Quick Tunnel operation, disable streaming.

    if data.get("stream") is True:

        return JSONResponse(

            content={

                "error": {

                    "message":

                        "Streaming is disabled on Cloudflare Quick Tunnel. "

                        "Use stream=false."

                }

            },

            status_code=400

        )

    try:

        response = requests.post(

            f"{OLLAMA_URL}/v1/chat/completions",

            json=data,

            timeout=1800

        )

        try:

            body = response.json()

        except Exception:

            body = {

                "error": response.text

            }

        return JSONResponse(

            content=body,

            status_code=response.status_code

        )

    except Exception as e:

        return JSONResponse(

            content={

                "error": str(e)

            },

            status_code=500

        )



@app.post("/v1/completions")

async def completions(request: Request):

    authenticate(request)

    data = await request.json()

    data["model"] = MODEL

    if data.get("stream") is True:

        return JSONResponse(

            content={

                "error": {

                    "message":

                        "Streaming is disabled on Cloudflare Quick Tunnel. "

                        "Use stream=false."

                }

            },

            status_code=400

        )

    try:

        response = requests.post(

            f"{OLLAMA_URL}/v1/completions",

            json=data,

            timeout=1800

        )

        try:

            body = response.json()

        except Exception:

            body = {

                "error": response.text

            }

        return JSONResponse(

            content=body,

            status_code=response.status_code

        )

    except Exception as e:

        return JSONResponse(

            content={

                "error": str(e)

            },

            status_code=500

        )

'''



with open(

    API_SERVER_FILE,

    "w"

) as f:

    f.write(server_code)



# ============================================================

# START API SERVER

# ============================================================

print()

print("Starting fresh API server...")

api_log = open(

    API_LOG_FILE,

    "w"

)

api_env = os.environ.copy()

api_process = subprocess.Popen(

    [

        sys.executable,

        "-m",

        "uvicorn",

        "ornith_api_server:app",

        "--host",

        API_HOST,

        "--port",

        str(API_PORT)

    ],

    stdout=api_log,

    stderr=subprocess.STDOUT,

    cwd="/content",

    env=api_env

)



write_pid(

    API_PID_FILE,

    api_process.pid

)



# ============================================================

# WAIT LOCAL API

# ============================================================

print()

print("Waiting for local API...")

local_ready = False

for i in range(30):

    try:

        r = requests.get(

            f"{LOCAL_API_URL}/health",

            timeout=3

        )

        if r.status_code == 200:

            local_ready = True

            break

    except Exception:

        pass

    time.sleep(1)



if not local_ready:

    print()

    print("LOCAL API FAILED")

    print()

    if os.path.exists(API_LOG_FILE):

        with open(

            API_LOG_FILE,

            "r"

        ) as f:

            print(

                f.read()[-15000:]

            )

    raise RuntimeError(

        "API server failed to start."

    )



print("Local API is running.")



# ============================================================

# CRITICAL LOCAL AUTH TEST

# ============================================================

print()

print("Testing local API authentication...")

local_headers = {

    "Authorization":

        f"Bearer {API_KEY}",

    "Content-Type":

        "application/json"

}



local_models = requests.get(

    f"{LOCAL_API_URL}/v1/models",

    headers=local_headers,

    timeout=10

)



print(

    "Local /v1/models HTTP:",

    local_models.status_code

)



if local_models.status_code != 200:

    print()

    print("LOCAL API AUTHENTICATION FAILED")

    print(

        local_models.text[:5000]

    )

    print()

    print(

        "This means the running API server does not have "

        "the same key stored in Drive."

    )

    print()

    if os.path.exists(API_LOG_FILE):

        with open(

            API_LOG_FILE,

            "r"

        ) as f:

            print(

                f.read()[-10000:]

            )

    raise RuntimeError(

        "Local API authentication failed."

    )



print("Local API authentication: OK")



# ============================================================

# 10/12 — CLOUDFLARE

# ============================================================

section("10/12 - CREATING PUBLIC API URL")



# ------------------------------------------------------------

# Download cloudflared

# ------------------------------------------------------------

if not os.path.exists(CLOUDFLARED):

    print(

        "Downloading cloudflared..."

    )

    subprocess.run(

        [

            "wget",

            "-q",

            "https://github.com/cloudflare/cloudflared/"

            "releases/latest/download/"

            "cloudflared-linux-amd64",

            "-O",

            CLOUDFLARED

        ],

        check=True

    )

    subprocess.run(

        [

            "chmod",

            "+x",

            CLOUDFLARED

        ],

        check=True

    )

else:

    print(

        "cloudflared already downloaded."

    )



# ------------------------------------------------------------

# Stop previous tunnel

# ------------------------------------------------------------

print()

print("Cleaning previous Cloudflare tunnel...")

kill_pid_file(TUNNEL_PID_FILE)

subprocess.run(

    "pkill -f 'cloudflared tunnel' || true",

    shell=True

)

time.sleep(2)



# ------------------------------------------------------------

# Start Quick Tunnel

# ------------------------------------------------------------

print()

print(

    "Starting Cloudflare Quick Tunnel..."

)

tunnel_log = open(

    CLOUDFLARE_LOG_FILE,

    "w"

)



tunnel_process = subprocess.Popen(

    [

        CLOUDFLARED,

        "tunnel",

        "--url",

        LOCAL_API_URL,

        "--no-autoupdate"

    ],

    stdout=tunnel_log,

    stderr=subprocess.STDOUT,

    text=True

)



write_pid(

    TUNNEL_PID_FILE,

    tunnel_process.pid

)



# ============================================================

# WAIT FOR CLOUDFLARE URL

# ============================================================

public_url = None

url_pattern = re.compile(

    r"https://[a-zA-Z0-9-]+\.trycloudflare\.com"

)



print()

print("Waiting for Cloudflare URL...")



for i in range(90):

    try:

        with open(

            CLOUDFLARE_LOG_FILE,

            "r"

        ) as f:

            log = f.read()

        matches = url_pattern.findall(log)

        if matches:

            public_url = matches[-1]

            break

    except Exception:

        pass

    time.sleep(1)



if not public_url:

    print()

    print(

        "Cloudflare failed."

    )

    print()

    if os.path.exists(

        CLOUDFLARE_LOG_FILE

    ):

        with open(

            CLOUDFLARE_LOG_FILE,

            "r"

        ) as f:

            print(

                f.read()[-15000:]

            )

    raise RuntimeError(

        "Cloudflare tunnel failed."

    )



print()

print("Cloudflare URL found:")

print(public_url)



# ============================================================

# 11/12 — VERIFY PUBLIC API

# ============================================================

section("11/12 - VERIFYING PUBLIC API")



headers = {

    "Authorization":

        f"Bearer {API_KEY}",

    "Content-Type":

        "application/json"

}



public_api_ready = False



# ------------------------------------------------------------

# Extract hostname

# ------------------------------------------------------------

from urllib.parse import urlparse

parsed = urlparse(public_url)

hostname = parsed.hostname

print()

print("Tunnel hostname:")

print(hostname)



# ------------------------------------------------------------

# DNS warm-up

# ------------------------------------------------------------

print()

print("Waiting for Cloudflare DNS...")

dns_ready = False

for i in range(60):

    try:

        ip = socket.gethostbyname(

            hostname

        )

        print(

            f"DNS ready: {hostname} -> {ip}"

        )

        dns_ready = True

        break

    except socket.gaierror:

        if i < 10 or i % 5 == 0:

            print(

                f"DNS not ready yet "

                f"({i + 1}/60)"

            )

        time.sleep(1)



if not dns_ready:

    print()

    print(

        "WARNING: DNS did not resolve."

    )

    print(

        "Cloudflare may still be propagating."

    )



# ------------------------------------------------------------

# Public verification

# ------------------------------------------------------------

print()

print(

    "Testing public API..."

)

for attempt in range(1, 41):

    print(

        f"Attempt {attempt}/40..."

    )

    try:

        # ----------------------------------------------------

        # Health

        # ----------------------------------------------------

        health = requests.get(

            public_url + "/health",

            timeout=15

        )

        print(

            "Health HTTP:",

            health.status_code

        )



        if health.status_code != 200:

            time.sleep(2)

            continue



        # ----------------------------------------------------

        # Authenticated models

        # ----------------------------------------------------

        models_response = requests.get(

            public_url + "/v1/models",

            headers=headers,

            timeout=20

        )



        print(

            "Models HTTP:",

            models_response.status_code

        )



        if models_response.status_code == 200:

            data = models_response.json()

            print()

            print("Models response:")

            print(

                json.dumps(

                    data,

                    indent=2,

                    ensure_ascii=False

                )

            )

            public_api_ready = True

            break



        elif models_response.status_code == 401:

            print(

                "ERROR: Public API returned 401."

            )

            print(

                "Response:",

                models_response.text[:1000]

            )



        else:

            print(

                "Models response:",

                models_response.text[:1000]

            )



    except requests.exceptions.RequestException as e:

        print(

            "Not ready:",

            str(e)

        )

    time.sleep(2)



# ------------------------------------------------------------

# FAILURE

# ------------------------------------------------------------

if not public_api_ready:

    print()

    print(

        "=" * 70

    )

    print(

        "PUBLIC API VERIFICATION FAILED"

    )

    print(

        "=" * 70

    )

    print()

    print(

        "IMPORTANT DIAGNOSTICS"

    )

    print(

        "Local API should already have passed authentication."

    )

    print()

    print(

        "Cloudflare log:"

    )

    if os.path.exists(

        CLOUDFLARE_LOG_FILE

    ):

        with open(

            CLOUDFLARE_LOG_FILE,

            "r"

        ) as f:

            print(

                f.read()[-15000:]

            )

    raise RuntimeError(

        "Public API verification failed."

    )



print()

print(

    "=" * 70

)

print(

    "PUBLIC API IS WORKING"

)

print(

    "=" * 70

)



# ============================================================

# REAL PUBLIC CHAT TEST

# ============================================================

print()

print(

    "Testing real public chat completion..."

)



chat_test_payload = {

    "model": MODEL,

    "messages": [

        {

            "role": "user",

            "content":

                "Reply with exactly: API ONLINE"

        }

    ],

    "stream": False,

    "max_tokens": 20

}



chat_test = requests.post(

    public_url + "/v1/chat/completions",

    headers=headers,

    json=chat_test_payload,

    timeout=600

)



print(

    "Chat HTTP:",

    chat_test.status_code

)



if chat_test.status_code != 200:

    print()

    print(

        "Chat test failed:"

    )

    print(

        chat_test.text[:5000]

    )

    raise RuntimeError(

        "Public chat API test failed."

    )



chat_json = chat_test.json()



answer = (

    chat_json

    .get(

        "choices",

        [{}]

    )[0]

    .get(

        "message",

        {}

    )

    .get(

        "content",

        ""

    )

)



print()

print(

    "Model response:"

)

print(answer)

print()

print(

    "REAL PUBLIC API TEST: OK"

)



# ============================================================

# 12/12 — SAVE API INFORMATION

# ============================================================

section("12/12 - SAVING API INFORMATION")



api_info = {

    "model":

        MODEL,

    "api_url":

        public_url,

    "base_url":

        public_url + "/v1",

    "api_key_file":

        API_KEY_FILE,

    "api_key":

        API_KEY,

    "chat_completions":

        public_url + "/v1/chat/completions",

    "models":

        public_url + "/v1/models",

    "health":

        public_url + "/health",

    "ollama_models_directory":

        MODEL_DIR,

    "gpu":

        GPU_INFO,

    "created_at":

        time.strftime(

            "%Y-%m-%d %H:%M:%S"

        ),

    "cloudflare":

        "Quick Tunnel",

    "streaming":

        False

}



with open(

    API_INFO_FILE,

    "w"

) as f:

    json.dump(

        api_info,

        f,

        indent=2,

        ensure_ascii=False

    )



try:

    os.chmod(

        API_INFO_FILE,

        0o600

    )

except Exception:

    pass



# ============================================================

# ============================================================
# FINAL OUTPUT — COMPACT TUI
# ============================================================

TUI.final(
    public_url=public_url,
    base_url=public_url + "/v1",
    model=MODEL,
    gpu=GPU_INFO,
)

_REAL_PRINT("")
_REAL_PRINT("  API KEY:")
_REAL_PRINT(f"  {API_KEY}")
_REAL_PRINT("")
_REAL_PRINT("  Quick copy config:")
_REAL_PRINT(f"  Base URL : {public_url}/v1")
_REAL_PRINT(f"  Model    : {MODEL}")
_REAL_PRINT("  Stream   : false")
_REAL_PRINT("")
_REAL_PRINT("  Files:")
_REAL_PRINT(f"  Model    : {MODEL_DIR}")
_REAL_PRINT(f"  API key  : {API_KEY_FILE}")
_REAL_PRINT(f"  API info : {API_INFO_FILE}")
_REAL_PRINT("")
_REAL_PRINT("  Note: Cloudflare Quick Tunnel URL is temporary and changes")
_REAL_PRINT("  when a new Colab runtime starts. The API key remains persistent.")
_REAL_PRINT("")
_REAL_PRINT("  ✓ Your Ornith API is fully operational.")
