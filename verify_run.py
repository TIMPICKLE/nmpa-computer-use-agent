# ============================================================
# Focused verification run.
# Pre-opens the browser on the NMPA search page, then starts the
# agent already "navigated" so we exercise the search-box flow
# (and the forced-search fallback) directly.
# ============================================================

import sys
import os
import time
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from agent import ComputerUseAgent

URL = "https://www.nmpa.gov.cn/datasearch/home-index.html#category=ylqx"

TASK = (
    "You are already on the NMPA medical device database search page in a web "
    "browser.\n\n"
    "Steps:\n"
    '1. Find the search input field on the page and type "联影" (United '
    "Imaging), then press Enter to search.\n"
    "2. For each result row, open it and extract: 产品名称, 注册证编号, "
    "注册人/生产企业, 管理类别, 型号/规格, 批准日期, 有效期至, 结构及组成, "
    "适用范围.\n"
    "3. When you have the data, call done() with everything as a JSON string.\n\n"
    "If you see a CAPTCHA, describe it. Collect data from all pages if there "
    "are multiple."
)


def main():
    print("Opening browser at NMPA search page...")
    os.startfile(URL)  # opens in the default browser
    time.sleep(10)      # let the (slow) page render

    agent = ComputerUseAgent(task=TASK, max_steps=40, search_keyword="联影")
    agent._navigated = True  # browser is already on the target page

    result = agent.run()
    print("\n" + "=" * 60)
    print("VERIFY RESULT")
    print("=" * 60)
    print(json.dumps(result, ensure_ascii=False, indent=2)[:2000])


if __name__ == "__main__":
    main()
