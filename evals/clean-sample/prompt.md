---
schema_version: "1.1"
name: clean-sample
description: A hardened pipeline
tags: [lenient]
runs: 3
max_turns: 60
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Agent]
---

/cicd:audit
