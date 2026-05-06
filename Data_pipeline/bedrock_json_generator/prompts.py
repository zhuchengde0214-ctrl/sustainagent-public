"""
Prompt templates for AWS Bedrock API calls.

All prompt constants are defined here and imported by bedrock_api_legacy.py.
For the rationale behind using .py over JSON/YAML for prompt management,
see README.md — "Prompt Management" section.
"""

GRAPH_JSON_PROMPT = """You are an expert system architecture analyzer using Claude 3.5 Sonnet.

Given the attached architecture diagram, do the following in order:

STEP 1 — Layer Identification
Identify and list the architectural layers present in the diagram.
For each layer, assign exactly one of the following types:
- FOUNDATION (technical prerequisites / shared infrastructure)
- ENABLEMENT (identity, verification, data chain capabilities)
- CORE (business artifact or passport)
- DOMAIN (metrics or data domains contained in the core artifact)
- CONSUMER (downstream systems, regulations, or applications)

Return the result as a numbered list in your analysis.

STEP 2 — Node Extraction
Extract all logical components in the diagram as nodes.
For each node, output:
- id: unique identifier (N1, N2, N3, ...)
- name: component name from diagram
- layer_type: must be one of [FOUNDATION, ENABLEMENT, CORE, DOMAIN, CONSUMER]
- short_description: 1 sentence, inferred from diagram text only

STEP 3 — Relationship Construction
Create directed edges between nodes using ONLY the following relations:
- contains        (CORE → DOMAIN only)
- depends_on      (CORE → ENABLEMENT or FOUNDATION)
- enabled_by      (ENABLEMENT → FOUNDATION)
- consumes        (CONSUMER → CORE)
- interoperates_with (CONSUMER ↔ CONSUMER)

DO NOT invent relations.
DO NOT connect nodes across incompatible layers.

STEP 4 — Validation
Before outputting the final graph, check:
- FOUNDATION nodes are never children of CORE via "contains"
- DOMAIN nodes are never parents of CORE
- CONSUMER nodes never depend_on FOUNDATION directly

If any violation exists, fix it before output.

STEP 5 — Output
Return a single JSON object with this EXACT schema:

{
  "schema_version": "1.0",
  "graph": {
    "direction": "TD",
    "nodes": [
      {
        "id": "N1",
        "name": "Component Name",
        "layer_type": "FOUNDATION|ENABLEMENT|CORE|DOMAIN|CONSUMER",
        "description": "One sentence description"
      }
    ],
    "edges": [
      {
        "from": "N1",
        "to": "N2",
        "relation": "contains|depends_on|enabled_by|consumes|interoperates_with"
      }
    ]
  },
  "validation_summary": {
    "layers_identified": ["FOUNDATION", "CORE", ...],
    "node_count_by_layer": {"FOUNDATION": 2, "CORE": 1, ...},
    "validation_passed": true,
    "issues_found": []
  },
  "notes": []
}

Critical requirements:
1. Output ONLY valid JSON. No markdown fences. No explanations.
2. All node IDs must be unique (N1, N2, ...)
3. All edge references must point to existing node IDs
4. Relations must match the allowed types exactly
5. Layer types must be exactly one of the 5 types listed
6. Before output, verify all validation rules in STEP 4

Model: Claude 3.5 Sonnet (anthropic.claude-3-5-sonnet-20240620-v1:0)
"""
