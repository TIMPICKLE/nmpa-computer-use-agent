# ============================================================
# Screen Capture Module
# Grabs the screen and encodes it for LLM vision input
# ============================================================

import io
import base64
from PIL import Image, ImageGrab


class ScreenCapture:
    """Captures screenshots and converts to base64 for API calls."""

    def __init__(self, quality=85, max_width=1920):
        self.quality = quality
        self.max_width = max_width

    def capture(self):
        """Grab the entire screen (all monitors) as a PIL Image."""
        return ImageGrab.grab(all_screens=True)

    def to_base64_png(self, img=None):
        """Convert image to base64-encoded PNG string."""
        if img is None:
            img = self.capture()
        if img.width > self.max_width:
            ratio = self.max_width / img.width
            new_h = int(img.height * ratio)
            img = img.resize((self.max_width, new_h), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode("ascii")

    def save(self, path, img=None):
        """Save screenshot to a file."""
        if img is None:
            img = self.capture()
        img.save(path, format="PNG")
        return path

    def capture_and_encode(self):
        """Convenience: capture + encode in one call."""
        return self.to_base64_png(self.capture())