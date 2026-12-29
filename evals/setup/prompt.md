---
schema_version: "1.1"
name: setup
description: Set up CI for an app without workflows
tags: [lenient]
runs: 3
max_turns: 80
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Agent]
---

/cicd:setup

I am away, so I answer now: the app is not deployed from GitHub yet, so only CI. I approve the files that you propose; write them.
