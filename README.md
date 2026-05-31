# Subtex

A human-trajectory capture kit for agentic workflows.

Subtex sits alongside any agent system and records what the human did during the same task — the tools they invoked, how their working document evolved, and the decisions they made (especially the options they rejected and *why*). Each run is stamped with one `trace_id`. The same workflow run by an agent (with Kalibr auto-instrumenting LLM calls) gets a paired `trace_id`. A static viewer lays both side-by-side so you can see where the human and agent diverged — and what reasoning the human used that the agent missed.

Status: in development.
