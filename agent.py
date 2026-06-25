# ============================================================
# Computer Use Agent - Main Loop
# Screenshot -> LLM (vision + tool calling) -> Execute action -> Repeat
# ============================================================

import time
import json
import os
import re
import traceback

from screenshot import ScreenCapture
from executor import ActionExecutor
from llm_client import LLMClient
from tools import get_tools
import config


# ---------------------------------------------------------------------------
# Anti-stuck safeguards
# ---------------------------------------------------------------------------
# How many *consecutive* steps the screen can look ~identical before we
# forcibly inject a "you're stuck, change strategy" message.
STUCK_SCREEN_THRESHOLD = 3
# How many *consecutive* times the same (action, x, y) is allowed before
# the agent is told to stop repeating itself.
STUCK_ACTION_THRESHOLD = 3
# How many times the agent is allowed to *forcibly* type the search keyword
# itself (bypassing the LLM) when the model keeps clicking without ever
# typing the query.  Vision models sometimes get fixated on clicking the
# search box and never emit type_text; this is the deterministic escape hatch.
MAX_FORCED_SEARCHES = 2
# Pixel-diff threshold for "screenshots look the same".  Lower = more
# sensitive.  Pixels that differ by <= this on a per-channel basis are
# counted as "unchanged".  A value of 4 catches "static UI" while still
# letting text cursors and anti-aliasing through.
PIXEL_DIFF_TOLERANCE = 4
# Fraction of pixels that must be *different* for two screenshots to be
# considered distinct.
SCREEN_CHANGE_MIN_FRAC = 0.005


def _img_to_small_gray(path):
    """Load an image and return a tiny grayscale bytearray for fast diffing."""
    from PIL import Image
    img = Image.open(path).convert("L").resize((128, 72))
    return img.tobytes()


def _screen_changed(prev_bytes, cur_bytes, tol=PIXEL_DIFF_TOLERANCE):
    """Return True if at least SCREEN_CHANGE_MIN_FRAC of pixels differ.

    A pixel is considered "changed" when |a - b| > tol on the grayscale
    value.  We sample a downscaled 128x72 image so this is very fast.
    """
    if prev_bytes is None or cur_bytes is None:
        return True
    if len(prev_bytes) != len(cur_bytes):
        return True
    diff_pixels = 0
    total = len(prev_bytes)
    for a, b in zip(prev_bytes, cur_bytes):
        if abs(a - b) > tol:
            diff_pixels += 1
    return (diff_pixels / total) >= SCREEN_CHANGE_MIN_FRAC


def _action_signature(name, args):
    """Compact signature for an action - used to detect repetition.

    For click/double_click we quantise coordinates to a 50-pixel grid so
    that the LLM can't bypass the stuck detector by nudging the cursor
    by 10-20 pixels each step.
    """
    if name in ("click", "double_click"):
        x = int(args.get("x", 0))
        y = int(args.get("y", 0))
        # Quantise to 50px grid: (1514,445) and (1540,445) -> same bucket
        qx = (x // 50) * 50
        qy = (y // 50) * 50
        return (name, qx, qy, args.get("button", "left"))
    if name == "key_press":
        return (name, str(args.get("keys", "")).lower())
    if name == "type_text":
        return (name, args.get("text", ""))
    if name == "scroll":
        return (name, int(args.get("x", 0)) // 50 * 50,
                int(args.get("y", 0)) // 50 * 50,
                args.get("direction", "down"))
    if name == "wait":
        return (name, float(args.get("seconds", 0)))
    return (name, json.dumps(args, sort_keys=True, ensure_ascii=False))


class ComputerUseAgent:

    def __init__(self, task="", max_steps=None, action_delay=None,
                 search_keyword=None):
        self.task = task
        # The query the agent is ultimately trying to type into a search box.
        # If not given explicitly, try to pull it out of the task text (the
        # first CJK string in quotes, e.g. type "联影" -> 联影).
        self.search_keyword = search_keyword or self._extract_keyword(task)
        self.max_steps = max_steps or config.MAX_STEPS
        self.screen = ScreenCapture(
            quality=config.JPEG_QUALITY,
            max_width=config.MAX_IMAGE_WIDTH,
        )
        self.executor = ActionExecutor(delay=config.ACTION_DELAY)
        self.llm = LLMClient(
            vision_base_url=config.VISION_API_BASE_URL,
            vision_api_key=config.VISION_API_KEY,
            vision_model=config.VISION_MODEL,
            text_base_url=config.TEXT_API_BASE_URL,
            text_api_key=config.TEXT_API_KEY,
            text_model=config.TEXT_MODEL,
        )
        self.tools = get_tools()
        self.history = []
        self.step_count = 0
        self.extracted_data = []
        self.done_summary = ""
        self.screenshot_dir = config.SCREENSHOT_DIR
        self.log_dir = config.LOG_DIR
        self.output_dir = config.OUTPUT_DIR
        # Anti-stuck state
        self._prev_screen_bytes = None
        self._stuck_screen_count = 0
        self._last_action_sig = None
        self._repeat_action_count = 0
        # Forced-search state: whether the search keyword has been typed yet,
        # the last place the model clicked (used as the focus target when we
        # force the search), and how many times we've forced it.
        self._keyword_typed = False
        self._last_click_xy = None
        self._forced_search_count = 0
        self._pending_hint = ""
        # Becomes True once the agent has plausibly loaded a web page (typed a
        # URL). The forced-search fallback is gated on this so we never type the
        # query while the model is still fumbling to open the browser.
        self._navigated = False
        config.ensure_dirs()

    @staticmethod
    def _extract_keyword(task):
        """Pull the search query out of the task text.

        Looks for the first run of CJK characters wrapped in straight or
        curly double quotes, e.g. 'type "联影"' -> '联影'. Returns None when
        nothing matches (the forced-search fallback is then disabled).
        """
        if not task:
            return None
        m = re.search(r'["“”]([一-鿿]{1,20})["“”]', task)
        return m.group(1) if m else None

    # ---- System prompt ----

    def _system_prompt(self):
        sw, sh = self.executor.size
        return (
            "You are a Computer Use agent that controls a Windows computer to accomplish tasks.\n"
            "You see screenshots of the screen and decide what action to take next.\n\n"
            "Available actions (via function calling):\n"
            "- click(x, y, button): Click at screen coordinates. button is 'left' or 'right'.\n"
            "- double_click(x, y): Double-click at coordinates.\n"
            "- type_text(text): Type a string of text at the cursor position.\n"
            "- key_press(keys): Press key combination, e.g. 'enter', 'ctrl+l', 'alt+tab'.\n"
            "- scroll(x, y, direction, amount): Scroll at position. direction='up'|'down'.\n"
            "- drag(start_x, start_y, end_x, end_y): Drag from one point to another.\n"
            "- move_mouse(x, y): Move mouse without clicking.\n"
            "- wait(seconds): Wait for page to load.\n"
            "- done(summary, data): Call when task is complete.\n\n"
            f"Screen resolution: {sw}x{sh} pixels. Origin is top-left.\n\n"
            "Rules:\n"
            "1. Look at the screenshot carefully before acting.\n"
            "2. After each action you will receive a new screenshot.\n"
            "3. Be patient - wait for pages to load before interacting.\n"
            "4. If a page does not respond, try refreshing (key_press 'f5') or navigating again.\n"
            "5. For text input: first click the input field, then type_text.\n"
            "6. For search: type text then key_press 'enter'.\n"
            "7. Scroll to see more content if the page is long.\n"
            "8. When you have found the requested information, call 'done' with a summary\n"
            "   and the extracted data as a JSON string in the 'data' parameter.\n"
            "9. If you encounter a popup or dialog, dismiss it before continuing.\n"
            "10. To open a URL: click the browser address bar (or press ctrl+l),\n"
            "    type the URL, then press enter.\n"
            "11. IMPORTANT: After clicking a search/input field, you MUST type text\n"
            "    in the very next step. Do NOT click the same field multiple times.\n"
            "    Click once to focus, then type_text immediately.\n\n"
            f"Task: {self.task}\n"
        )

    # ---- Logging ----

    def _log(self, msg):
        ts = time.strftime("%H:%M:%S")
        entry = f"[{ts} Step {self.step_count}] {msg}"
        print(entry)
        log_path = os.path.join(self.log_dir, "agent.log")
        # Write in UTF-8 so Chinese characters survive.
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(entry + "\n")

    def _save_screenshot(self, img, step):
        path = os.path.join(self.screenshot_dir, f"step_{step:04d}.png")
        img.save(path)
        return path

    # ---- Tool call execution ----

    def _execute_tool_call(self, tool_call):
        name = tool_call.function.name
        try:
            args = json.loads(tool_call.function.arguments)
        except json.JSONDecodeError:
            args = {}

        self._log(f"Action: {name}({json.dumps(args, ensure_ascii=False)})")

        action = dict(args)
        action["type"] = name

        # Track progress toward the search so the forced-search fallback knows
        # when it is (and is not) still needed.
        if name in ("click", "double_click"):
            self._last_click_xy = (int(args.get("x", 0)), int(args.get("y", 0)))
        if name == "type_text":
            text = str(args.get("text", ""))
            if self.search_keyword and self.search_keyword in text:
                self._keyword_typed = True
            # A URL being typed means the browser is up and we're navigating to
            # a real page -> the search box becomes a meaningful target.
            low = text.lower()
            if any(tok in low for tok in ("http", "www.", ".gov", ".com", ".cn")):
                self._navigated = True

        if name == "done":
            self.done_summary = args.get("summary", "")
            data_str = args.get("data", "")
            try:
                parsed = json.loads(data_str)
                self.extracted_data = parsed if isinstance(parsed, list) else [parsed]
            except (json.JSONDecodeError, TypeError):
                self.extracted_data = [{"raw": data_str}] if data_str else []
            self._log(f"DONE: {self.done_summary}")
            self._log(f"Data items: {len(self.extracted_data)}")
            return json.dumps({"status": "done", "summary": self.done_summary},
                              ensure_ascii=False)

        result = self.executor.execute(action)
        if not result.get("ok"):
            self._log(f"Action failed: {result.get('error')}")
        return json.dumps(result, ensure_ascii=False)

    # ---- Forced search fallback ----

    def _force_search(self):
        """Deterministically type the search keyword and submit it.

        Called when the model is stuck clicking the search area but has never
        emitted type_text for the query. We focus the field at the model's
        most recent click (its own best guess at where the box is), clear any
        stray text, type the keyword via the executor (clipboard paste handles
        CJK), and press Enter. This bypasses the LLM for the one step it keeps
        failing. The result lands in history as tool messages so the model can
        carry on extracting from the results page.
        """
        kw = self.search_keyword
        self._forced_search_count += 1
        focus = self._last_click_xy or (self.executor.screen_w // 2,
                                        self.executor.screen_h // 2)
        self._log(
            f"FORCED SEARCH #{self._forced_search_count}: model never typed "
            f"the query; typing '{kw}' at {focus} and pressing Enter."
        )
        seq = [
            {"type": "click", "x": focus[0], "y": focus[1]},
            {"type": "key_press", "keys": "ctrl+a"},
            {"type": "type_text", "text": kw},
            {"type": "key_press", "keys": "enter"},
        ]
        results = []
        for act in seq:
            res = self.executor.execute(act)
            if not res.get("ok"):
                self._log(f"  forced step failed: {act['type']}: {res.get('error')}")
            results.append({"action": act["type"], "result": res})

        self._keyword_typed = True
        # Note the intervention in history (ends on an assistant turn so role
        # alternation stays clean) and queue a hint for the next prompt.
        self.history.append({
            "role": "assistant",
            "content": (
                f"[system intervention] You repeatedly clicked without typing. "
                f"I have typed the search keyword \"{kw}\" into the focused "
                f"field and pressed Enter for you. The results should now be "
                f"loading."
            ),
        })
        self._pending_hint = (
            f"\n\n[NOTE] The search for \"{kw}\" was submitted automatically. "
            f"Wait for results to load, then read and extract the requested "
            f"fields. Do NOT click the search box again."
        )
        return results

    # ---- Main loop ----

    def run(self):
        self._log(f"Starting task: {self.task}")
        self._log(f"Screen size: {self.executor.size}")
        self._log(f"Max steps: {self.max_steps}")

        for step in range(self.max_steps):
            self.step_count = step

            # 1. Take screenshot
            img = self.screen.capture()
            shot_path = self._save_screenshot(img, step)
            image_b64 = self.screen.to_base64_png(img)
            self._log(f"Screenshot: {shot_path}")

            # 2. Detect "screen didn't change" / repeated-action stuck state
            cur_screen_bytes = _img_to_small_gray(shot_path)
            screen_changed = _screen_changed(self._prev_screen_bytes,
                                             cur_screen_bytes)
            self._prev_screen_bytes = cur_screen_bytes
            if screen_changed:
                self._stuck_screen_count = 0
            else:
                self._stuck_screen_count += 1
            if self._stuck_screen_count >= STUCK_SCREEN_THRESHOLD:
                self._log(
                    f"STUCK: screen has not visibly changed for "
                    f"{self._stuck_screen_count} steps - injecting recovery prompt"
                )
            if self._repeat_action_count >= STUCK_ACTION_THRESHOLD:
                self._log(
                    f"STUCK: same action repeated "
                    f"{self._repeat_action_count} times - injecting recovery prompt"
                )

            # 2b. Forced-search escape hatch: if the model is stuck (screen
            # frozen or repeating the same click) and has never typed the
            # search keyword, type it ourselves instead of nagging the model
            # yet again. This is the deterministic fix for the model fixating
            # on clicking the search box without ever entering the query.
            stuck = (self._stuck_screen_count >= STUCK_SCREEN_THRESHOLD
                     or self._repeat_action_count >= STUCK_ACTION_THRESHOLD)
            if (self.search_keyword and self._navigated and not self._keyword_typed
                    and stuck and self._forced_search_count < MAX_FORCED_SEARCHES):
                self._force_search()
                self._stuck_screen_count = 0
                self._repeat_action_count = 0
                self._last_action_sig = None
                time.sleep(config.SCREENSHOT_DELAY)
                continue

            # 3. Build messages
            messages = [{"role": "system", "content": self._system_prompt()}]
            messages.extend(self.history)
            user_text = (
                f"Step {step + 1}/{self.max_steps}. "
                f"Here is the current screen. What action should I take next?"
            )
            if (self._stuck_screen_count >= STUCK_SCREEN_THRESHOLD
                    or self._repeat_action_count >= STUCK_ACTION_THRESHOLD):
                user_text += (
                    "\n\n[RECOVERY HINT] You are stuck - you have been "
                    "repeating the same click in the same area without "
                    "progress. STOP clicking. Your NEXT action MUST be "
                    "different from what you just did. Specifically:\n"
                    "  - If you are on a search page and see a search box: "
                    "call type_text with the search keyword right now.\n"
                    "  - If you already typed text: press Enter (key_press "
                    "'enter') to submit the search.\n"
                    "  - If the page is loading: call wait(3).\n"
                    "  - If nothing works: press F5 to reload.\n"
                    "  - If you see results: call done with the data.\n"
                    "Do NOT click the same area again."
                )
                # Reset counters so we don't keep nagging every step.
                self._stuck_screen_count = 0
                self._repeat_action_count = 0
            if self._pending_hint:
                user_text += self._pending_hint
                self._pending_hint = ""
            messages.append({
                "role": "user",
                "content": [
                    {"type": "text", "text": user_text},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{image_b64}"
                        }
                    }
                ]
            })

            # 4. Call LLM
            try:
                response = self.llm.chat(messages, self.tools)
            except Exception as e:
                self._log(f"LLM error: {e}")
                traceback.print_exc()
                time.sleep(3)
                continue

            msg = response.choices[0].message
            finish = response.choices[0].finish_reason
            self._log(f"LLM response: finish={finish}")

            # 5. Process tool calls
            if msg.tool_calls:
                tool_results = []
                done_flag = False
                for tc in msg.tool_calls:
                    try:
                        tc_args = json.loads(tc.function.arguments)
                    except json.JSONDecodeError:
                        tc_args = {}
                    result_str = self._execute_tool_call(tc)
                    tool_results.append({
                        "tool_call_id": tc.id,
                        "result": result_str,
                    })
                    if tc.function.name == "done":
                        done_flag = True

                    # Track repeated actions for stuck detection
                    sig = _action_signature(tc.function.name, tc_args)
                    if sig == self._last_action_sig:
                        self._repeat_action_count += 1
                    else:
                        self._repeat_action_count = 1
                        self._last_action_sig = sig

                # Add assistant message with tool_calls to history
                assistant_msg = {"role": "assistant", "content": msg.content or ""}
                assistant_msg["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        }
                    }
                    for tc in msg.tool_calls
                ]
                self.history.append(assistant_msg)

                # Add tool results
                for tr in tool_results:
                    self.history.append({
                        "role": "tool",
                        "tool_call_id": tr["tool_call_id"],
                        "content": tr["result"],
                    })

                if done_flag:
                    self._log("Task completed.")
                    self.save_data()
                    return {
                        "success": True,
                        "steps": step + 1,
                        "data": self.extracted_data,
                        "summary": self.done_summary,
                        "data_file": os.path.join(self.output_dir, "extracted_data.json"),
                        "log_file": os.path.join(self.log_dir, "agent.log"),
                        "final_status": "completed",
                    }
            else:
                # No tool call - model gave text only
                text_resp = msg.content or ""
                self._log(f"Text response: {text_resp[:200]}")
                self.history.append({"role": "assistant", "content": text_resp})
                self.history.append({
                    "role": "user",
                    "content": "Please use the available tools to take action. "
                               "Call 'done' when the task is complete."
                })

            time.sleep(config.SCREENSHOT_DELAY)

        self._log(f"Reached max steps ({self.max_steps}) without completion.")
        self.save_data()
        return {
            "success": False,
            "steps": self.max_steps,
            "data": self.extracted_data,
            "reason": "max_steps_reached",
            "data_file": os.path.join(self.output_dir, "extracted_data.json"),
            "log_file": os.path.join(self.log_dir, "agent.log"),
            "final_status": "max_steps",
        }

    # ---- Save data ----

    def save_data(self):
        data_path = os.path.join(self.output_dir, "extracted_data.json")
        with open(data_path, "w", encoding="utf-8") as f:
            json.dump({
                "task": self.task,
                "summary": self.done_summary,
                "data": self.extracted_data,
                "steps": self.step_count + 1,
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            }, f, ensure_ascii=False, indent=2)
        self._log(f"Data saved to {data_path}")
        return data_path
