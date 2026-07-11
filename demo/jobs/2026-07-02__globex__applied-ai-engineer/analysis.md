<!-- SAMPLE DATA — fictional analysis for the apply-it demo pack. Globex is not a real company. -->

# Analysis — Globex · Applied AI Engineer

- **Job ID:** 2026-07-02__globex__applied-ai-engineer
- **Source:** apply-it demo pack (fictional listing)
- **Date:** 2026-07-01
- **Match score:** 78/100
- **Verdict:** APPLY

## Rationale

This role asks for exactly the kind of agentic-workflow engineering the demo persona's master CV
supports: designing AI skills and lifecycle hooks, wiring ticket context into reviewed automation
tasks, and keeping a human reviewer in the loop for every production-touching action. Alex Doe's
Ticket-to-Task Pipeline and Context Layering Toolkit (`demo/profile/cv_master.example.md`) map
directly onto "turn ticket/issue context into planned, reviewed automation tasks" and "reusable AI
skills, lifecycle hooks, and escalation gates." The demo persona's browser-based UI test-framework
experience at NimbusWorks and Cascade Robotics covers the stated test-framework maintenance
requirement.

## Top gaps

1. **No large-team CI/CD ownership** — the demo CV shows Jenkins/GitHub Actions exposure but not
   large-org pipeline ownership; a real analysis would flag this as a minor gap, not a blocker.
2. **No named LLM-provider integration work** — the persona's GenAI work is agentic-workflow and
   MCP/CLI tooling built on top of AI coding assistants, not direct provider-API integration; the
   JD doesn't require this, so it is not scored as a gap here.

## Positioning

Mode: **AI SDLC / DevTools** (from the fictional `positioning_mode` field in
`demo/data/jobs.json`), confidence 0.74. This is illustrative data for the demo pack, not a real
positioning-oracle run.

<!-- SAMPLE DATA — end of fictional analysis. apply-it-public demo. -->
