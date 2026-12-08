#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Deep Investigation of Qwen3 Thinking Behavior

Inspects the complete raw Ollama response to understand:
1. Whether thinking/reasoning tokens are in separate fields
2. Whether thinking can be disabled
3. The actual cause of 1938 token generation
4. Optimal configuration for fast, valid responses
"""

import sys
import time
import json
import requests
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.configuration import config
from backend.agent.tools import registry

# Build planning prompts
tools_summary = "\n".join(
    f"  - {t['name']}: {t['description']}"
    for t in registry.list_tools()
)

user_request = "Search the knowledge base for confined space safety procedures. Then calculate 150% of 4 hours."

# Original verbose prompt
VERBOSE_PROMPT = f"""You are a planning agent inside a secure, local-only AI workbench.
Available tools:
{tools_summary}

User request: {user_request}

Create a concise execution plan as a JSON array.
Each item must have: "step" (int), "goal" (str), "tool" (str, must be one of the tool names above).
Return ONLY the JSON array, no explanation.
Example: [{{"step":1,"goal":"Find relevant passages","tool":"kb_search"}}]"""

# Shorter, more directive prompt
COMPACT_PROMPT = f"""Task: {user_request}

Tools: kb_search, read_document, calculate, analyse_spreadsheet, generate_report, vision_analysis

Create a 1-2 step plan. Output compact JSON only:
[{{"step":1,"goal":"...","tool":"..."}}]"""

# Ultra-short prompt
MINIMAL_PROMPT = f"""Plan this task using available tools: {user_request}
Tools: kb_search, read_document, calculate, analyse_spreadsheet, generate_report, vision_analysis
Output JSON: [{{"step":1,"goal":"...","tool":"..."}}]"""


def inspect_response(test_name: str, payload: dict, timeout: int = 180):
    """
    Run test and dump complete raw response for inspection.
    """
    print("\n" + "=" * 80)
    print(f"TEST: {test_name}")
    print("=" * 80)
    print(f"Payload: {json.dumps(payload, indent=2)}")
    print(f"\nSending request...")
    
    start = time.time()
    
    try:
        resp = requests.post(
            config.ollama.chat_url,
            json=payload,
            timeout=timeout,
        )
        
        elapsed = time.time() - start
        
        if resp.status_code != 200:
            print(f"\n[ERROR] HTTP {resp.status_code}")
            print(resp.text)
            return None
        
        result = resp.json()
        
        print(f"\n[SUCCESS] Response received in {elapsed:.1f}s")
        
        # Dump COMPLETE raw response
        print("\n" + "-" * 80)
        print("COMPLETE RAW RESPONSE:")
        print("-" * 80)
        print(json.dumps(result, indent=2))
        print("-" * 80)
        
        # Extract key fields
        message = result.get("message", {})
        content = message.get("content", "")
        
        # Check for thinking-related fields
        thinking_fields = [
            "thinking", "reasoning", "thoughts", "internal",
            "scratchpad", "work", "chain_of_thought"
        ]
        
        found_thinking = {}
        for field in thinking_fields:
            if field in result:
                found_thinking[field] = result[field]
            if field in message:
                found_thinking[f"message.{field}"] = message[field]
        
        # Analyze content
        content_lines = content.split('\n')
        
        print(f"\n" + "-" * 80)
        print("ANALYSIS:")
        print("-" * 80)
        print(f"Response time: {elapsed:.1f}s")
        print(f"eval_count (tokens): {result.get('eval_count', 0)}")
        print(f"eval_duration: {result.get('eval_duration', 0) / 1e9:.2f}s")
        print(f"prompt_eval_count: {result.get('prompt_eval_count', 0)}")
        print(f"prompt_eval_duration: {result.get('prompt_eval_duration', 0) / 1e9:.2f}s")
        print(f"\nContent length: {len(content)} chars")
        print(f"Content lines: {len(content_lines)}")
        print(f"Thinking fields found: {list(found_thinking.keys())}")
        
        # Check for valid JSON
        has_valid_json = False
        try:
            start_idx = content.find("[")
            end_idx = content.rfind("]")
            if start_idx >= 0 and end_idx > start_idx:
                json_str = content[start_idx:end_idx+1]
                parsed = json.loads(json_str)
                has_valid_json = isinstance(parsed, list) and len(parsed) > 0
                print(f"Valid JSON plan: YES ({len(parsed)} steps)")
        except Exception as e:
            print(f"Valid JSON plan: NO ({e})")
        
        # Show content preview
        print(f"\nContent preview (first 1000 chars):")
        print("-" * 80)
        print(content[:1000])
        if len(content) > 1000:
            print(f"\n... (truncated, {len(content) - 1000} more chars)")
        print("-" * 80)
        
        # Calculate token efficiency
        if result.get('eval_count', 0) > 0:
            efficiency = len(content) / result['eval_count']
            print(f"\nToken efficiency: {efficiency:.2f} chars/token")
            print(f"Expected: 3-4 chars/token for JSON")
            if efficiency < 1.0:
                print(f"⚠️  WARNING: Generating {1/efficiency:.1f}x more tokens than visible chars!")
        
        return result
        
    except requests.exceptions.Timeout:
        elapsed = time.time() - start
        print(f"\n[TIMEOUT] Request timed out after {elapsed:.1f}s")
        return None
        
    except Exception as exc:
        elapsed = time.time() - start
        print(f"\n[ERROR] {exc}")
        return None


print("=" * 80)
print("QWEN3 THINKING BEHAVIOR INVESTIGATION")
print("=" * 80)
print(f"\nModel: {config.agent.model}")
print(f"Endpoint: {config.ollama.chat_url}")

# ============================================================================
# TEST 1: Baseline - Inspect complete response
# ============================================================================

result1 = inspect_response(
    "1. BASELINE - No options, verbose prompt",
    payload={
        "model": config.agent.model,
        "messages": [{"role": "user", "content": VERBOSE_PROMPT}],
        "stream": False,
    },
    timeout=180,
)

# ============================================================================
# TEST 2: Check if 'think' parameter exists
# ============================================================================

result2 = inspect_response(
    "2. WITH think=False (if supported)",
    payload={
        "model": config.agent.model,
        "messages": [{"role": "user", "content": VERBOSE_PROMPT}],
        "stream": False,
        "think": False,  # Try as top-level parameter
    },
    timeout=180,
)

# ============================================================================
# TEST 3: Try think=False in options
# ============================================================================

result3 = inspect_response(
    "3. WITH think=False in options",
    payload={
        "model": config.agent.model,
        "messages": [{"role": "user", "content": VERBOSE_PROMPT}],
        "stream": False,
        "options": {
            "think": False,  # Try in options
        },
    },
    timeout=180,
)

# ============================================================================
# TEST 4: Compact prompt, no limits
# ============================================================================

result4 = inspect_response(
    "4. COMPACT PROMPT - No options",
    payload={
        "model": config.agent.model,
        "messages": [{"role": "user", "content": COMPACT_PROMPT}],
        "stream": False,
    },
    timeout=180,
)

# ============================================================================
# TEST 5: Minimal prompt, no limits
# ============================================================================

result5 = inspect_response(
    "5. MINIMAL PROMPT - No options",
    payload={
        "model": config.agent.model,
        "messages": [{"role": "user", "content": MINIMAL_PROMPT}],
        "stream": False,
    },
    timeout=180,
)

# ============================================================================
# TEST 6: Compact prompt with num_predict=256
# ============================================================================

result6 = inspect_response(
    "6. COMPACT PROMPT + num_predict=256",
    payload={
        "model": config.agent.model,
        "messages": [{"role": "user", "content": COMPACT_PROMPT}],
        "stream": False,
        "options": {
            "num_predict": 256,
            "temperature": 0.1,
        },
    },
    timeout=180,
)

# ============================================================================
# TEST 7: Minimal prompt with num_predict=256
# ============================================================================

result7 = inspect_response(
    "7. MINIMAL PROMPT + num_predict=256",
    payload={
        "model": config.agent.model,
        "messages": [{"role": "user", "content": MINIMAL_PROMPT}],
        "stream": False,
        "options": {
            "num_predict": 256,
            "temperature": 0.1,
        },
    },
    timeout=180,
)

# ============================================================================
# TEST 8: Compact prompt with num_predict=512
# ============================================================================

result8 = inspect_response(
    "8. COMPACT PROMPT + num_predict=512",
    payload={
        "model": config.agent.model,
        "messages": [{"role": "user", "content": COMPACT_PROMPT}],
        "stream": False,
        "options": {
            "num_predict": 512,
            "temperature": 0.1,
        },
    },
    timeout=180,
)

# ============================================================================
# SUMMARY
# ============================================================================

print("\n" + "=" * 80)
print("SUMMARY OF FINDINGS")
print("=" * 80)

results = [
    ("Verbose baseline", result1),
    ("think=False top-level", result2),
    ("think=False in options", result3),
    ("Compact prompt", result4),
    ("Minimal prompt", result5),
    ("Compact + num_predict=256", result6),
    ("Minimal + num_predict=256", result7),
    ("Compact + num_predict=512", result8),
]

print(f"\n{'Test':<30} {'Time':<10} {'Tokens':<10} {'Chars':<10} {'Valid':<10}")
print("-" * 80)

fastest_valid = None

for test_name, result in results:
    if result and result.get("eval_count"):
        content_len = len(result.get("message", {}).get("content", ""))
        tokens = result["eval_count"]
        total_time = result.get("total_duration", 0) / 1e9
        
        # Check validity
        content = result.get("message", {}).get("content", "")
        is_valid = False
        try:
            start_idx = content.find("[")
            end_idx = content.rfind("]")
            if start_idx >= 0 and end_idx > start_idx:
                json_str = content[start_idx:end_idx+1]
                parsed = json.loads(json_str)
                is_valid = isinstance(parsed, list) and len(parsed) > 0
        except:
            pass
        
        print(f"{test_name:<30} {total_time:>8.1f}s {tokens:>9} {content_len:>9} {'YES' if is_valid else 'NO':<10}")
        
        if is_valid and (fastest_valid is None or total_time < fastest_valid[1]):
            fastest_valid = (test_name, total_time, tokens, content_len)
    else:
        print(f"{test_name:<30} {'FAIL':<10} {'-':<10} {'-':<10} {'-':<10}")

print("\n" + "-" * 80)
if fastest_valid:
    print(f"FASTEST VALID CONFIGURATION: {fastest_valid[0]}")
    print(f"  Time: {fastest_valid[1]:.1f}s")
    print(f"  Tokens: {fastest_valid[2]}")
    print(f"  Output length: {fastest_valid[3]} chars")
    print(f"  Token efficiency: {fastest_valid[3] / fastest_valid[2]:.2f} chars/token")
else:
    print("NO VALID CONFIGURATION FOUND")

print("\n" + "=" * 80)
print("INVESTIGATION COMPLETE")
print("=" * 80)
