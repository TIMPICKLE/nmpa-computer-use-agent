# ============================================================
# Main entry point - Computer Use Agent to scrape NMPA
# for United Imaging (联影) medical device information
# ============================================================

import sys
import os
import json
import time

# Force UTF-8 for stdout/stderr so Chinese characters render correctly
# on Windows terminals (default code page is GBK / cp936).
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import ensure_dirs, OUTPUT_DIR, MAX_STEPS
from agent import ComputerUseAgent
import config


TASK = (
    'Go to the NMPA medical device database search page directly.\n\n'
    'Steps:\n'
    '1. Open a web browser (Edge or Chrome) and go to '
    'https://www.nmpa.gov.cn/datasearch/home-index.html#category=ylqx\n'
    '2. On this page, find the search input field and type "联影" '
    '(United Imaging) to search for medical devices.\n'
    '3. For each result found, extract:\n'
    '   - Device name (产品名称)\n'
    '   - Registration number (注册证编号)\n'
    '   - Applicant/manufacturer (注册人/生产企业)\n'
    '   - Product category (管理类别)\n'
    '   - Model/specification (型号/规格)\n'
    '   - Registration date (批准日期)\n'
    '   - Expiry date (有效期至)\n'
    '   - Product structure (结构及组成)\n'
    '   - Scope of use (适用范围)\n'
    '4. Save all extracted data as JSON in the done() call\n\n'
    'If multiple pages of results exist, collect data from all pages.\n'
    'If you encounter a CAPTCHA, describe what you see.'
)


def main():
    ensure_dirs()

    auto_start = "--auto" in sys.argv or "-y" in sys.argv
    max_steps = None
    if "--steps" in sys.argv:
        idx = sys.argv.index("--steps")
        max_steps = int(sys.argv[idx + 1])

    agent = ComputerUseAgent(task=TASK, max_steps=max_steps,
                             search_keyword="联影")

    print("=" * 60)
    print("  Computer Use Agent - NMPA Device Search")
    print("  Target: United Imaging (联影) medical devices")
    print("=" * 60)
    print(f"  Vision model:  {agent.llm.vision_model}  ({config.VISION_API_BASE_URL})")
    print(f"  Text model:    {agent.llm.text_model}  ({config.TEXT_API_BASE_URL})")
    print(f"  Screen size:   {agent.executor.size[0]}x{agent.executor.size[1]}")
    print()
    print("  WARNING: The agent will control your mouse and keyboard.")
    print("  DO NOT touch your mouse or keyboard while it runs.")
    print("  Move mouse to the top-left corner to emergency-stop.")
    print("  Press Ctrl+C to stop at any time.")
    print("=" * 60)

    if not auto_start:
        try:
            input("\n  Press Enter to start... ")
        except (KeyboardInterrupt, EOFError):
            print("\n  Aborted.")
            return
    else:
        print("\n  Auto-start mode: starting in 2 seconds...")
        time.sleep(2)

    start_time = time.time()

    try:
        result = agent.run()
    except KeyboardInterrupt:
        print("\n\n  [Interrupted by user]")
        agent.save_data()
        result = {
            "success": False,
            "final_status": "interrupted",
            "data_file": os.path.join(OUTPUT_DIR, "extracted_data.json"),
            "log_file": os.path.join(agent.log_dir, "agent.log"),
        }

    elapsed = time.time() - start_time

    print("\n" + "=" * 60)
    print("  TASK RESULT")
    print("=" * 60)
    print(f"  Status:      {result.get('final_status', 'unknown')}")
    print(f"  Steps:       {result.get('steps', '?')}")
    print(f"  Elapsed:     {elapsed:.1f}s")
    print(f"  Data file:   {result.get('data_file', 'N/A')}")
    print(f"  Log file:    {result.get('log_file', 'N/A')}")
    if result.get("summary"):
        print(f"  Summary:     {result['summary'][:200]}")
    print("=" * 60)

    # Show extracted data preview
    data_file = result.get("data_file")
    if data_file and os.path.exists(data_file):
        with open(data_file, "r", encoding="utf-8") as f:
            saved = json.load(f)
        items = saved.get("data", [])
        print(f"\n  Extracted {len(items)} data item(s).")
        if items:
            print("\n  Preview (first item):")
            print(json.dumps(items[0], ensure_ascii=False, indent=2)[:500])
    print("\n" + "=" * 60)


if __name__ == "__main__":
    main()
