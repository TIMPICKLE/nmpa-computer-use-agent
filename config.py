# Computer Use Agent - Configuration Module
import os


# === API Configuration ===

# Vision model: mimo (sees screenshots, returns tool calls)
# Set the key via the VISION_API_KEY environment variable (see .env.example).
VISION_API_BASE_URL = os.environ.get("VISION_API_BASE_URL", "https://api.xiaomimimo.com/v1")
VISION_API_KEY = os.environ.get("VISION_API_KEY", "<your-vision-api-key>")
VISION_MODEL = os.environ.get("VISION_MODEL", "mimo-v2.5")

# Text/reasoning model: deepseek-v4-pro via DeepSeek (Anthropic-compatible endpoint)
# Set the key via the TEXT_API_KEY environment variable (see .env.example).
TEXT_API_BASE_URL = os.environ.get("TEXT_API_BASE_URL", "https://api.deepseek.com/anthropic")
TEXT_API_KEY = os.environ.get("TEXT_API_KEY", "<your-deepseek-api-key>")
TEXT_MODEL = os.environ.get("TEXT_MODEL", "deepseek-v4-pro")

# Legacy single-endpoint vars (kept for backward compat, unused now)
API_BASE_URL = VISION_API_BASE_URL
API_KEY = VISION_API_KEY

# === Agent Behavior ===
MAX_STEPS = 80
# Bumped from 1.0 -> 2.0: NMPA pages are slow to render after a click,
# and the LLM was repeatedly clicking before the page could update.
SCREENSHOT_DELAY = 2.0
ACTION_DELAY = 1.0
MAX_IMAGE_WIDTH = 1920
MAX_IMAGE_HEIGHT = 1080
JPEG_QUALITY = 85

# === Output ===
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
SCREENSHOT_DIR = os.path.join(OUTPUT_DIR, "screenshots")
LOG_DIR = os.path.join(OUTPUT_DIR, "logs")


def ensure_dirs():
    for d in (OUTPUT_DIR, SCREENSHOT_DIR, LOG_DIR):
        os.makedirs(d, exist_ok=True)
