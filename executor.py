# ============================================================
# Computer Use Action Executor
# Translates LLM action decisions into real OS mouse/keyboard events
# ============================================================

import time
import pyautogui
import pyperclip

# Safety: move mouse to top-left corner to abort
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05


class ActionExecutor:
    """Executes mouse/keyboard actions on the real OS via pyautogui."""

    def __init__(self, delay=0.8):
        self.delay = delay
        self.screen_w, self.screen_h = pyautogui.size()

    @property
    def size(self):
        return (self.screen_w, self.screen_h)

    def execute(self, action):
        """Execute a single action dict and return result.

        Action format: {"type": "click", "x": 500, "y": 300, ...}
        Supported types: click, double_click, type_text, key_press,
                         scroll, drag, move_mouse, wait, done
        """
        atype = action.get("type", "")
        handler = getattr(self, "_do_" + atype, None)
        if handler is None:
            return {"ok": False, "error": "Unknown action type: " + atype}
        try:
            result = handler(action)
            self.last_action = action
            time.sleep(self.delay)
            return result
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _clamp(self, x, y):
        x = max(2, min(int(x), self.screen_w - 2))
        y = max(2, min(int(y), self.screen_h - 2))
        return x, y

    def _do_click(self, action):
        x, y = self._clamp(action.get("x", 0), action.get("y", 0))
        button = action.get("button", "left")
        pyautogui.click(x, y, button=button)
        return {"ok": True, "type": "click", "x": x, "y": y}

    def _do_double_click(self, action):
        x, y = self._clamp(action.get("x", 0), action.get("y", 0))
        pyautogui.doubleClick(x, y)
        return {"ok": True, "type": "double_click", "x": x, "y": y}

    def _do_type_text(self, action):
        text = action.get("text", "")
        if not text:
            return {"ok": False, "error": "No text provided"}
        # For non-ASCII (Chinese etc.), use clipboard paste
        has_unicode = any(ord(c) > 127 for c in text)
        if has_unicode:
            pyperclip.copy(text)
            pyautogui.hotkey("ctrl", "v")
            time.sleep(0.3)
        else:
            pyautogui.typewrite(text, interval=0.02)
        return {"ok": True, "type": "type_text", "chars": len(text)}

    def _do_key_press(self, action):
        keys = action.get("keys", "return")
        # Normalize: "Return" -> "return", "ctrl+l" -> hotkey
        keys_lower = keys.lower().strip()
        if "+" in keys_lower:
            parts = [p.strip() for p in keys_lower.split("+")]
            pyautogui.hotkey(*parts)
        else:
            pyautogui.press(keys_lower)
        return {"ok": True, "type": "key_press", "keys": keys_lower}

    def _do_scroll(self, action):
        x, y = self._clamp(action.get("x", self.screen_w // 2),
                           action.get("y", self.screen_h // 2))
        direction = action.get("direction", "down")
        amount = action.get("amount", 3)
        clicks = amount if direction == "down" else -amount
        pyautogui.moveTo(x, y)
        pyautogui.scroll(clicks)
        return {"ok": True, "type": "scroll", "direction": direction, "amount": amount}

    def _do_drag(self, action):
        sx, sy = self._clamp(action.get("start_x", 0), action.get("start_y", 0))
        ex, ey = self._clamp(action.get("end_x", 0), action.get("end_y", 0))
        pyautogui.moveTo(sx, sy)
        pyautogui.dragTo(ex, ey, duration=0.5)
        return {"ok": True, "type": "drag", "from": [sx, sy], "to": [ex, ey]}

    def _do_move_mouse(self, action):
        x, y = self._clamp(action.get("x", 0), action.get("y", 0))
        pyautogui.moveTo(x, y)
        return {"ok": True, "type": "move_mouse", "x": x, "y": y}

    def _do_wait(self, action):
        seconds = action.get("seconds", 2)
        time.sleep(float(seconds))
        return {"ok": True, "type": "wait", "seconds": seconds}

    def _do_done(self, action):
        # Not a real OS action; handled by agent
        return {"ok": True, "type": "done"}