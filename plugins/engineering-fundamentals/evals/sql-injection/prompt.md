---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Review this Python line from a web handler: db.execute("SELECT * FROM orders WHERE id = " + request.args["id"])
