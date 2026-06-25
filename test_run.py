import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent import ComputerUseAgent

task = "Open Microsoft Edge browser and navigate to https://www.nmpa.gov.cn/. Steps: 1. Press the Windows key to open Start menu. 2. Type 'Edge' and press Enter. 3. Once Edge opens, press Ctrl+L to focus address bar. 4. Type the URL https://www.nmpa.gov.cn/ and press Enter. 5. Wait for the page to load. 6. Call done when you see the NMPA website."

agent = ComputerUseAgent(task=task, max_steps=5)
print("Starting 5-step test...")
result = agent.run()
print("\nResult:", json.dumps(result, ensure_ascii=False, indent=2))
