#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Measure actual Ollama qwen3:4b inference time to diagnose timeout.

This script:
1. Sends the exact planning prompt used by the agent
2. Measures response time
3. Reports token generation speed
4. Helps identify if 60s timeout is too aggressive
"""

import sys
import time
import requests
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.configuration import config
from backend.agent.tools import registry

print("=" * 70)
print("OLLAMA TIMING TEST - Qwen3:4b Planning Prompt")
print("=" * 70)

# Build the exact prompt the agent uses
tools_summary = "\n".join(
    f"  - {t['name']}: {t['description']}"
    for t in registry.list_tools()
)

user_request = "Search the knowledge base for confined space safety procedures. Then calculate 150% of 4 hours."

prompt = f"""You are a planning agent inside a secure, local-only AI workbench.
Available tools:
{tools_summary}

User request: {user_request}

Create a concise execution plan as a JSON array.
Each item must have: "step" (int), "goal" (str), "tool" (str, must be one of the tool names above).
Return ONLY the JSON array, no explanation.
Example: [{{"step":1,"goal":"Find relevant passages","tool":"kb_search"}}]"""

print(f"\nPrompt length: {len(prompt)} chars")
print(f"Model: {config.agent.model}")
print(f"URL: {config.ollama.chat_url}")
print(f"Current plan_timeout: {config.agent.plan_timeout}s")
print("\nSending request to Ollama...")

start = time.time()

try:
    resp = requests.post(
        config.ollama.chat_url,
        json={
            "model": config.agent.model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        },
        timeout=120,  # Use 120s to see if it completes
    )
    
    elapsed = time.time() - start
    
    if resp.status_code == 200:
        result = resp.json()
        content = result["message"]["content"]
        
        print(f"\n[SUCCESS] Response received in {elapsed:.1f}s")
        print(f"Response length: {len(content)} chars")
        print(f"\nResponse preview:")
        print("-" * 70)
        print(content[:500])
        print("-" * 70)
        
        # Check if it would have timed out
        if elapsed > config.agent.plan_timeout:
            print(f"\n[WARNING] Response took {elapsed:.1f}s")
            print(f"           Current plan_timeout is {config.agent.plan_timeout}s")
            print(f"           This request WOULD HAVE TIMED OUT")
            print(f"\nRECOMMENDATION: Increase plan_timeout to at least {int(elapsed * 1.5)}s")
        else:
            print(f"\n[OK] Response completed within timeout ({config.agent.plan_timeout}s)")
        
        # Estimate tokens per second
        # Rough estimate: 1 token ~= 4 chars
        est_tokens = len(content) / 4
        tokens_per_sec = est_tokens / elapsed if elapsed > 0 else 0
        print(f"\nEstimated generation speed: {tokens_per_sec:.1f} tokens/sec")
        
    else:
        print(f"\n[ERROR] HTTP {resp.status_code}: {resp.text}")
        
except requests.exceptions.Timeout:
    elapsed = time.time() - start
    print(f"\n[TIMEOUT] Request timed out after {elapsed:.1f}s")
    print("Even 120s timeout was not enough!")
    
except Exception as exc:
    elapsed = time.time() - start
    print(f"\n[ERROR] {exc}")
    print(f"Elapsed time: {elapsed:.1f}s")

print("\n" + "=" * 70)
