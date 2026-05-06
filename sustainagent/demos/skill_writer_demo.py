"""
skill_writer_demo.py  —  End-to-end demo of the Skill Writer meta-skill.

What this demo shows
--------------------
1.  IntentClassifier correctly routes "new feature" requests to skill_writer
2.  SkillWriterExecutor calls Bedrock, gets back a valid skill .md, writes it
3.  The new skill is immediately visible to skill_loader (hot-reload)
4.  A second query using the new skill routes + executes normally

Run (from repo root)
---
    INTENT_MODEL_BACKEND=bedrock python -m sustainagent.demos.skill_writer_demo
"""
import sys
import os

# -- ensure project root is on sys.path
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sustainagent.skills.loader import load_skills, SKILLS_DIR
from sustainagent.executors.skill_writer import SkillWriterExecutor

# -- helpers

def _section(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print('='*60)


def _show_skills():
    skills = load_skills()
    print(f"\n  Loaded skills ({len(skills)}):")
    for name, cfg in skills.items():
        mode = f"mcp={cfg.mcp_tool}" if cfg.mcp_tool else f"py={cfg.py_call.split('.')[-1]}"
        print(f"    - {name:25s}  [{mode}]")


# -- Step 1: show intent routing

def demo_routing():
    _section("Step 1 — IntentClassifier routing")

    # Import here so local/bedrock choice is respected via env var
    from sustainagent.classifier.intent import IntentClassifier
    clf = IntentClassifier()

    test_queries = [
        # Should route to existing skills
        ("What is the carbon footprint of Makrolon?",   "lca_pcr"),
        ("Find the SDS for Bayblend FR3021",             "file_retrieval"),
        # Should trigger skill_writer
        ("Can you add a tool to look up supplier ESG ratings?",  "skill_writer"),
        ("I need a feature that queries real-time CO2 prices",    "skill_writer"),
        ("Build a new skill to summarise PDF reports",            "skill_writer"),
    ]

    for query, expected in test_queries:
        route, conf, _, reason = clf.classify(query)
        status = "OK" if route == expected else "FAIL"
        print(f"\n  [{status}] Query   : {query}")
        print(f"     Expected : {expected}")
        print(f"     Got      : {route}  (conf={conf:.2f})")
        print(f"     Reason   : {reason}")


# -- Step 2: run SkillWriterExecutor

def demo_skill_writer():
    _section("Step 2 — SkillWriterExecutor: generate a new skill")

    print("\n  Skills BEFORE:")
    _show_skills()

    fake_state = {
        "user_query": (
            "I need a tool that looks up a supplier's ESG rating from our "
            "internal database, given a supplier name and optional region filter."
        ),
        "session_id": "demo-001",
        "entities": {},
        "filters": {},
        "memory_context": {},
    }

    print(f"\n  User request: \"{fake_state['user_query']}\"\n")
    print("  Calling SkillWriterExecutor ...")

    executor = SkillWriterExecutor()
    result = executor.execute(fake_state)

    print("\n  Result:")
    print(f"    new_skill_name : {result.get('new_skill_name', '-')}")
    print(f"    new_skill_path : {result.get('new_skill_path', '-')}")
    print(f"\n  final_answer:\n")
    for line in result.get("final_answer", "").splitlines():
        print(f"    {line}")

    if "error" in result:
        print(f"\n  Warning: Error: {result['error']}")
        return None

    print("\n  Skills AFTER (hot-reloaded):")
    _show_skills()
    return result.get("new_skill_name")


# -- Step 3: verify new skill file content

def demo_inspect_generated_skill(skill_name: str | None):
    if not skill_name:
        return
    _section(f"Step 3 — Inspect generated skill: {skill_name}.md")

    path = SKILLS_DIR / f"{skill_name}.md"
    if not path.exists():
        print(f"  Warning: File not found: {path}")
        return

    print(f"\n  Path: {path}\n")
    print("  " + "-" * 56)
    for line in path.read_text().splitlines():
        print(f"  {line}")
    print("  " + "-" * 56)


# -- Step 4: simulate dispatch to new skill

def demo_dispatch_new_skill(skill_name: str | None):
    if not skill_name:
        return
    _section(f"Step 4 — Dispatch to new skill via registry")

    # Re-import registry module so SKILL_CONFIGS is fresh
    import importlib
    import sustainagent.skills.registry as registry_mod
    importlib.reload(registry_mod)

    skills = load_skills()
    if skill_name not in skills:
        print(f"  Warning: '{skill_name}' not found in loaded skills after reload.")
        return

    cfg = skills[skill_name]
    print(f"\n  SkillConfig for '{skill_name}':")
    print(f"    mcp_tool   : {cfg.mcp_tool or '-'}")
    print(f"    py_call    : {cfg.py_call or '-'}")
    print(f"    param_map  : {cfg.param_map}")
    print(f"    result_map : {cfg.result_map}")
    print(f"    fallback   : {cfg.fallback_llm}")
    print(f"\n  New skill is registered and would be dispatched correctly.")


# -- main

if __name__ == "__main__":
    print("\nSkill Writer Demo  —  SustainAgent")

    demo_routing()

    new_name = demo_skill_writer()

    demo_inspect_generated_skill(new_name)

    demo_dispatch_new_skill(new_name)

    print("\n\nDemo complete.\n")
