#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Controlled Ollama Performance Measurement

Tests qwen3:4b with the exact planning prompt under different configurations:
1. No explicit options (baseline - current behavior)
2. With num_predict=128
3. With num_predict=128 and thinking disabled (if supported)

Measures actual timing, token counts, and response quality.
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

# Build the exact planning prompt used by the agent
tools_summary = "\n".join(
    f"  - {t['name']}: {t['description']}"
    for t in registry.list_tools()
)

user_request = "Search the knowledge base for confined space safety procedures. Then calculate 150% of 4 hours."

PLANNING_PROMPT = f"""You are a planning agent inside a secure, local-only AI workbench.
Available tools:
{tools_summary}

User request: {user_request}

Create a concise execution plan as a JSON array.
Each item must have: "step" (int), "goal" (str), "tool" (str, must be one of the tool names above).
Return ONLY the JSON array, no explanation.
Example: [{{"step":1,"goal":"Find relevant passages","tool":"kb_search"}}]"""

print("=" * 80)
print("OLLAMA PERFORMANCE MEASUREMENT - Qwen3:4b Planning")
print("=" * 80)
print(f"\nModel: {config.agent.model}")
print(f"Endpoint: {config.ollama.chat_url}")
print(f"Prompt length: {len(PLANNING_PROMPT)} chars")
print(f"Estimated prompt tokens: ~{len(PLANNING_PROMPT) // 4}")


def run_test(test_name: str, payload: dict, timeout: int = 180) -> dict:
    """
    Run a single test with given payload.
    
    Returns dict with:
    - success: bool
    - response_time: float
    - content: str
    - metadata: dict (from Ollama response)
    - error: str (if failed)
    """
    print(f"\n{'-' * 80}")
    print(f"TEST: {test_name}")
    print(f"{'-' * 80}")
    print(f"Payload options: {json.dumps(payload.get('options', {}), indent=2)}")
    print(f"Timeout: {timeout}s")
    print("\nSending request...")
    
    start = time.time()
    
    try:
        resp = requests.post(
            config.ollama.chat_url,
            json=payload,
            timeout=timeout,
        )
        
        elapsed = time.time() - start
        
        if resp.status_code != 200:
            return {
                "success": False,
                "response_time": elapsed,
                "error": f"HTTP {resp.status_code}: {resp.text}",
            }
        
        result = resp.json()
        content = result.get("message", {}).get("content", "")
        
        # Extract metadata
        metadata = {
            "eval_count": result.get("eval_count", 0),
            "eval_duration": result.get("eval_duration", 0),
            "prompt_eval_count": result.get("prompt_eval_count", 0),
            "prompt_eval_duration": result.get("prompt_eval_duration", 0),
            "total_duration": result.get("total_duration", 0),
            "load_duration": result.get("load_duration", 0),
        }
        
        # Calculate derived metrics
        eval_duration_sec = metadata["eval_duration"] / 1e9 if metadata["eval_duration"] else 0
        prompt_eval_duration_sec = metadata["prompt_eval_duration"] / 1e9 if metadata["prompt_eval_duration"] else 0
        load_duration_sec = metadata["load_duration"] / 1e9 if metadata["load_duration"] else 0
        
        tokens_per_sec = metadata["eval_count"] / eval_duration_sec if eval_duration_sec > 0 else 0
        
        # Check for thinking tags
        has_thinking = "<think>" in content.lower() or "<thinking>" in content.lower()
        
        # Check for valid JSON
        has_valid_json = False
        try:
            # Try to extract JSON array
            start_idx = content.find("[")
            end_idx = content.rfind("]")
            if start_idx >= 0 and end_idx > start_idx:
                json_str = content[start_idx:end_idx+1]
                parsed = json.loads(json_str)
                has_valid_json = isinstance(parsed, list) and len(parsed) > 0
        except:
            pass
        
        # Print results
        print(f"\n[SUCCESS] Response received in {elapsed:.1f}s")
        print(f"\nTiming Breakdown:")
        print(f"  Model loading:       {load_duration_sec:>8.2f}s")
        print(f"  Prompt evaluation:   {prompt_eval_duration_sec:>8.2f}s ({metadata['prompt_eval_count']} tokens)")
        print(f"  Generation:          {eval_duration_sec:>8.2f}s ({metadata['eval_count']} tokens)")
        print(f"  Total (measured):    {elapsed:>8.2f}s")
        print(f"  Total (reported):    {metadata['total_duration']/1e9:>8.2f}s")
        
        print(f"\nGeneration Speed:")
        print(f"  Tokens/second:       {tokens_per_sec:>8.2f}")
        print(f"  Seconds/token:       {1/tokens_per_sec if tokens_per_sec > 0 else 0:>8.2f}")
        
        print(f"\nResponse Analysis:")
        print(f"  Response length:     {len(content)} chars")
        print(f"  Has <think> tags:    {'YES' if has_thinking else 'NO'}")
        print(f"  Valid JSON plan:     {'YES' if has_valid_json else 'NO'}")
        
        print(f"\nResponse preview (first 500 chars):")
        print("-" * 80)
        print(content[:500])
        if len(content) > 500:
            print(f"\n... (truncated, {len(content) - 500} more chars)")
        print("-" * 80)
        
        return {
            "success": True,
            "response_time": elapsed,
            "content": content,
            "metadata": metadata,
            "has_thinking": has_thinking,
            "has_valid_json": has_valid_json,
            "tokens_per_sec": tokens_per_sec,
        }
        
    except requests.exceptions.Timeout:
        elapsed = time.time() - start
        print(f"\n[TIMEOUT] Request timed out after {elapsed:.1f}s")
        return {
            "success": False,
            "response_time": elapsed,
            "error": f"Timeout after {elapsed:.1f}s",
        }
        
    except Exception as exc:
        elapsed = time.time() - start
        print(f"\n[ERROR] {exc}")
        return {
            "success": False,
            "response_time": elapsed,
            "error": str(exc),
        }


# ============================================================================
# TEST CONFIGURATIONS
# ============================================================================

print("\n" + "=" * 80)
print("STARTING CONTROLLED TESTS")
print("=" * 80)

results = {}

# Test 1: Baseline (current behavior - no options)
results["baseline"] = run_test(
    "1. BASELINE - No explicit options (current behavior)",
    payload={
        "model": config.agent.model,
        "messages": [{"role": "user", "content": PLANNING_PROMPT}],
        "stream": False,
    },
    timeout=180,
)

# Test 2: With num_predict=128
results["num_predict_128"] = run_test(
    "2. WITH num_predict=128",
    payload={
        "model": config.agent.model,
        "messages": [{"role": "user", "content": PLANNING_PROMPT}],
        "stream": False,
        "options": {
            "num_predict": 128,
        },
    },
    timeout=180,
)

# Test 3: With num_predict=128 and temperature=0.1 (more focused)
results["num_predict_128_temp"] = run_test(
    "3. WITH num_predict=128, temperature=0.1",
    payload={
        "model": config.agent.model,
        "messages": [{"role": "user", "content": PLANNING_PROMPT}],
        "stream": False,
        "options": {
            "num_predict": 128,
            "temperature": 0.1,
        },
    },
    timeout=180,
)

# Test 4: Aggressive limit - num_predict=64
results["num_predict_64"] = run_test(
    "4. AGGRESSIVE - num_predict=64",
    payload={
        "model": config.agent.model,
        "messages": [{"role": "user", "content": PLANNING_PROMPT}],
        "stream": False,
        "options": {
            "num_predict": 64,
            "temperature": 0.1,
        },
    },
    timeout=180,
)

# ============================================================================
# SUMMARY
# ============================================================================

print("\n" + "=" * 80)
print("SUMMARY OF ALL TESTS")
print("=" * 80)

print(f"\n{'Test':<30} {'Time':<10} {'Tokens':<10} {'tok/s':<10} {'Valid':<10} {'Think':<10}")
print("-" * 80)

for test_name, result in results.items():
    if result["success"]:
        time_str = f"{result['response_time']:.1f}s"
        tokens_str = str(result['metadata']['eval_count'])
        tps_str = f"{result['tokens_per_sec']:.2f}"
        valid_str = "YES" if result['has_valid_json'] else "NO"
        think_str = "YES" if result['has_thinking'] else "NO"
    else:
        time_str = f"{result['response_time']:.1f}s"
        tokens_str = "FAIL"
        tps_str = "-"
        valid_str = "-"
        think_str = "-"
    
    print(f"{test_name:<30} {time_str:<10} {tokens_str:<10} {tps_str:<10} {valid_str:<10} {think_str:<10}")

# ============================================================================
# RECOMMENDATIONS
# ============================================================================

print("\n" + "=" * 80)
print("RECOMMENDATIONS")
print("=" * 80)

successful_tests = [(name, r) for name, r in results.items() if r["success"] and r["has_valid_json"]]

if not successful_tests:
    print("\n[CRITICAL] No tests produced valid output!")
    print("All configurations either timed out or produced invalid responses.")
else:
    # Find fastest valid configuration
    fastest = min(successful_tests, key=lambda x: x[1]["response_time"])
    
    print(f"\nFastest valid configuration: {fastest[0]}")
    print(f"  Response time: {fastest[1]['response_time']:.1f}s")
    print(f"  Tokens generated: {fastest[1]['metadata']['eval_count']}")
    print(f"  Generation speed: {fastest[1]['tokens_per_sec']:.2f} tokens/sec")
    print(f"  Has thinking: {'YES' if fastest[1]['has_thinking'] else 'NO'}")
    
    # Calculate recommended timeout
    recommended_timeout = int(fastest[1]['response_time'] * 1.5)
    
    print(f"\nRecommended configuration:")
    print(f"  plan_timeout: {recommended_timeout}s")
    
    # Determine optimal num_predict
    if "num_predict_64" in [t[0] for t in successful_tests]:
        print(f"  plan_max_tokens: 64")
    elif "num_predict_128" in [t[0] for t in successful_tests]:
        print(f"  plan_max_tokens: 128")
    else:
        print(f"  plan_max_tokens: 256 (use with caution)")
    
    print(f"  temperature: 0.1 (more focused)")

print("\n" + "=" * 80)
print("TEST COMPLETE")
print("=" * 80)
