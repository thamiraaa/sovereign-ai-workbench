#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Planning Model A/B Test

Compares qwen3:4b, qwen2.5-coder:3b, and llama3.2:latest for the PLAN phase.

Measures:
- Inference time
- Token counts
- Generation speed
- JSON validity
- Tool name validation
- Plan correctness
- Response completeness

No production code changes.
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

# Get registered tool names for validation
VALID_TOOLS = {t['name'] for t in registry.list_tools()}

# Build the EXACT planning prompt used by agent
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


def validate_plan(content: str) -> dict:
    """
    Validate a planning response.
    
    Returns:
    - is_valid_json: bool
    - plan: list or None
    - all_tools_valid: bool
    - invalid_tools: list
    - has_correct_sequence: bool
    - is_complete: bool
    - issues: list of strings
    """
    result = {
        "is_valid_json": False,
        "plan": None,
        "all_tools_valid": False,
        "invalid_tools": [],
        "has_correct_sequence": False,
        "is_complete": False,
        "issues": [],
    }
    
    # Check for JSON
    try:
        start_idx = content.find("[")
        end_idx = content.rfind("]")
        
        if start_idx < 0 or end_idx < 0 or end_idx <= start_idx:
            result["issues"].append("No JSON array found in response")
            return result
        
        json_str = content[start_idx:end_idx+1]
        plan = json.loads(json_str)
        
        if not isinstance(plan, list):
            result["issues"].append("JSON is not an array")
            return result
        
        if len(plan) == 0:
            result["issues"].append("Empty plan array")
            return result
        
        result["is_valid_json"] = True
        result["plan"] = plan
        
    except json.JSONDecodeError as e:
        result["issues"].append(f"JSON parse error: {e}")
        return result
    
    # Validate structure
    for i, step in enumerate(plan):
        if not isinstance(step, dict):
            result["issues"].append(f"Step {i} is not a dict")
            continue
        
        if "step" not in step:
            result["issues"].append(f"Step {i} missing 'step' field")
        if "goal" not in step:
            result["issues"].append(f"Step {i} missing 'goal' field")
        if "tool" not in step:
            result["issues"].append(f"Step {i} missing 'tool' field")
        
        # Validate tool name
        tool_name = step.get("tool")
        if tool_name and tool_name not in VALID_TOOLS:
            result["invalid_tools"].append(tool_name)
    
    result["all_tools_valid"] = len(result["invalid_tools"]) == 0
    
    # Check for correct sequence
    # Expected: 1. kb_search, 2. calculate
    if len(plan) >= 2:
        step1_tool = plan[0].get("tool")
        step2_tool = plan[1].get("tool")
        
        if step1_tool == "kb_search" and step2_tool == "calculate":
            result["has_correct_sequence"] = True
        else:
            result["issues"].append(
                f"Wrong sequence: {step1_tool}, {step2_tool} "
                f"(expected: kb_search, calculate)"
            )
    elif len(plan) == 1:
        result["issues"].append("Plan has only 1 step (expected 2)")
    
    # Check completeness (no truncation)
    result["is_complete"] = result["is_valid_json"] and len(result["issues"]) == 0
    
    return result


def test_model(model_name: str, test_num: int, options: dict = None, timeout: int = 180):
    """
    Test a single model for planning capability.
    """
    print(f"\n{'=' * 80}")
    print(f"MODEL: {model_name} (Test #{test_num})")
    print(f"{'=' * 80}")
    
    if options:
        print(f"Options: {json.dumps(options, indent=2)}")
    
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": PLANNING_PROMPT}],
        "stream": False,
    }
    
    if options:
        payload["options"] = options
    
    print(f"Timeout: {timeout}s")
    print("Sending request...")
    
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
            print(resp.text[:500])
            return None
        
        result = resp.json()
        content = result.get("message", {}).get("content", "")
        
        # Extract metadata
        meta = {
            "model": model_name,
            "test_num": test_num,
            "response_time": elapsed,
            "total_duration": result.get("total_duration", 0) / 1e9,
            "load_duration": result.get("load_duration", 0) / 1e9,
            "prompt_eval_count": result.get("prompt_eval_count", 0),
            "prompt_eval_duration": result.get("prompt_eval_duration", 0) / 1e9,
            "eval_count": result.get("eval_count", 0),
            "eval_duration": result.get("eval_duration", 0) / 1e9,
            "content_length": len(content),
            "done_reason": result.get("done_reason", ""),
        }
        
        # Calculate speeds
        if meta["eval_duration"] > 0 and meta["eval_count"] > 0:
            meta["tokens_per_sec"] = meta["eval_count"] / meta["eval_duration"]
        else:
            meta["tokens_per_sec"] = 0
        
        # Validate plan
        validation = validate_plan(content)
        
        # Print results
        print(f"\n[SUCCESS] Response received in {elapsed:.1f}s")
        
        print(f"\nTiming:")
        print(f"  Model loading:       {meta['load_duration']:>8.2f}s")
        print(f"  Prompt evaluation:   {meta['prompt_eval_duration']:>8.2f}s ({meta['prompt_eval_count']} tokens)")
        print(f"  Generation:          {meta['eval_duration']:>8.2f}s ({meta['eval_count']} tokens)")
        print(f"  Tokens/second:       {meta['tokens_per_sec']:>8.2f}")
        print(f"  Done reason:         {meta['done_reason']}")
        
        print(f"\nValidation:")
        print(f"  Valid JSON:          {'YES' if validation['is_valid_json'] else 'NO'}")
        print(f"  All tools valid:     {'YES' if validation['all_tools_valid'] else 'NO'}")
        if validation['invalid_tools']:
            print(f"  Invalid tools:       {', '.join(validation['invalid_tools'])}")
        print(f"  Correct sequence:    {'YES' if validation['has_correct_sequence'] else 'NO'}")
        print(f"  Complete response:   {'YES' if validation['is_complete'] else 'NO'}")
        
        if validation['issues']:
            print(f"\nIssues:")
            for issue in validation['issues']:
                print(f"  - {issue}")
        
        # Show plan if valid
        if validation['plan']:
            print(f"\nPlan ({len(validation['plan'])} steps):")
            for step in validation['plan']:
                print(f"  {step.get('step')}. {step.get('tool')} - {step.get('goal', '')[:60]}")
        
        # Show response preview
        print(f"\nResponse preview (first 500 chars):")
        print("-" * 80)
        print(content[:500])
        if len(content) > 500:
            print(f"... ({len(content) - 500} more chars)")
        print("-" * 80)
        
        return {**meta, **validation}
        
    except requests.exceptions.Timeout:
        elapsed = time.time() - start
        print(f"\n[TIMEOUT] Request timed out after {elapsed:.1f}s")
        return {
            "model": model_name,
            "test_num": test_num,
            "response_time": elapsed,
            "error": "timeout",
        }
        
    except Exception as exc:
        elapsed = time.time() - start
        print(f"\n[ERROR] {exc}")
        return {
            "model": model_name,
            "test_num": test_num,
            "response_time": elapsed,
            "error": str(exc),
        }


print("=" * 80)
print("PLANNING MODEL A/B TEST")
print("=" * 80)
print(f"\nPrompt length: {len(PLANNING_PROMPT)} chars")
print(f"Registered tools: {', '.join(VALID_TOOLS)}")
print(f"Expected plan: 2 steps (kb_search, calculate)")

results = []

# ============================================================================
# TEST GROUP 1: qwen3:4b (baseline)
# ============================================================================

print(f"\n\n{'#' * 80}")
print("TEST GROUP 1: qwen3:4b (Current Model)")
print(f"{'#' * 80}")

# Test 1a: No limits (baseline)
results.append(test_model("qwen3:4b", 1, options=None, timeout=180))

# Test 1b: With num_predict=1024 (more tokens)
results.append(test_model("qwen3:4b", 2, options={"num_predict": 1024}, timeout=120))

# ============================================================================
# TEST GROUP 2: qwen2.5-coder:3b
# ============================================================================

print(f"\n\n{'#' * 80}")
print("TEST GROUP 2: qwen2.5-coder:3b (Smaller, No Thinking)")
print(f"{'#' * 80}")

# Test 2a: No limits
results.append(test_model("qwen2.5-coder:3b", 1, options=None, timeout=180))

# Test 2b: With num_predict=512
results.append(test_model("qwen2.5-coder:3b", 2, options={"num_predict": 512, "temperature": 0.1}, timeout=120))

# ============================================================================
# TEST GROUP 3: llama3.2:latest
# ============================================================================

print(f"\n\n{'#' * 80}")
print("TEST GROUP 3: llama3.2:latest (CPU Optimized)")
print(f"{'#' * 80}")

# Test 3a: No limits
results.append(test_model("llama3.2:latest", 1, options=None, timeout=180))

# Test 3b: With num_predict=512
results.append(test_model("llama3.2:latest", 2, options={"num_predict": 512, "temperature": 0.1}, timeout=120))

# ============================================================================
# SUMMARY
# ============================================================================

print(f"\n\n{'=' * 80}")
print("SUMMARY - ALL TESTS")
print(f"{'=' * 80}")

print(f"\n{'Model':<25} {'Test':<6} {'Time':<10} {'Tokens':<10} {'tok/s':<10} {'Valid':<8} {'Correct':<8}")
print("-" * 90)

for r in results:
    if r and "error" not in r:
        model_str = r['model']
        test_str = f"#{r['test_num']}"
        time_str = f"{r['response_time']:.1f}s"
        tokens_str = str(r['eval_count'])
        tps_str = f"{r['tokens_per_sec']:.2f}"
        valid_str = "YES" if r.get('is_valid_json') else "NO"
        correct_str = "YES" if r.get('has_correct_sequence') else "NO"
        
        print(f"{model_str:<25} {test_str:<6} {time_str:<10} {tokens_str:<10} {tps_str:<10} {valid_str:<8} {correct_str:<8}")
    elif r:
        model_str = r['model']
        test_str = f"#{r['test_num']}"
        error_str = r.get('error', 'unknown')
        print(f"{model_str:<25} {test_str:<6} FAIL ({error_str})")

# ============================================================================
# ANALYSIS
# ============================================================================

print(f"\n{'=' * 80}")
print("ANALYSIS")
print(f"{'=' * 80}")

# Filter successful tests
successful = [r for r in results if r and "error" not in r and r.get('is_valid_json')]

if not successful:
    print("\n[CRITICAL] NO VALID RESPONSES FROM ANY MODEL!")
else:
    # Group by model
    by_model = {}
    for r in successful:
        model = r['model']
        if model not in by_model:
            by_model[model] = []
        by_model[model].append(r)
    
    print(f"\nValid responses by model:")
    for model, tests in by_model.items():
        avg_time = sum(t['response_time'] for t in tests) / len(tests)
        avg_tokens = sum(t['eval_count'] for t in tests) / len(tests)
        avg_speed = sum(t['tokens_per_sec'] for t in tests) / len(tests)
        all_correct = all(t.get('has_correct_sequence', False) for t in tests)
        
        print(f"\n{model}:")
        print(f"  Tests: {len(tests)}/{len([r for r in results if r and r['model'] == model])}")
        print(f"  Avg time: {avg_time:.1f}s")
        print(f"  Avg tokens: {avg_tokens:.0f}")
        print(f"  Avg speed: {avg_speed:.2f} tok/s")
        print(f"  All correct: {'YES' if all_correct else 'NO'}")
    
    # Find fastest correct response
    correct_responses = [r for r in successful if r.get('has_correct_sequence')]
    
    if correct_responses:
        fastest = min(correct_responses, key=lambda x: x['response_time'])
        
        print(f"\n{'=' * 80}")
        print("RECOMMENDED CONFIGURATION")
        print(f"{'=' * 80}")
        print(f"\nFastest CORRECT planning model: {fastest['model']}")
        print(f"  Response time: {fastest['response_time']:.1f}s")
        print(f"  Tokens: {fastest['eval_count']}")
        print(f"  Speed: {fastest['tokens_per_sec']:.2f} tok/s")
        print(f"  Complete: {'YES' if fastest['is_complete'] else 'NO'}")
        
        # Calculate speedup vs qwen3:4b baseline
        qwen3_baseline = next((r for r in results if r and r['model'] == 'qwen3:4b' and r['test_num'] == 1), None)
        if qwen3_baseline and "error" not in qwen3_baseline:
            speedup = qwen3_baseline['response_time'] / fastest['response_time']
            print(f"  Speedup vs qwen3:4b: {speedup:.1f}x faster")
        
        print(f"\nRecommended configuration:")
        print(f"  model = \"{fastest['model']}\"")
        print(f"  plan_timeout = {int(fastest['response_time'] * 1.5)}")

print(f"\n{'=' * 80}")
print("TEST COMPLETE")
print(f"{'=' * 80}")
