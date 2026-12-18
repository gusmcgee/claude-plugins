---
tags: [skill-workshop]
max_turns: 80
timeout_seconds: 1500
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, Agent]
---

the tiny plugin's word counter is off. `python3 plugins/tiny/skills/tiny/scripts/wordcount.py "hello  world"` (two spaces) prints 3, it should be 2. can you fix it
