# Hugging Face Space frontmatter

Compass was deployed as a Hugging Face Space (Docker SDK). Hugging Face reads
its Space settings from a YAML block at the very top of the `README.md` in the
Space repository. We keep that block here, unchanged, so the GitHub README opens
with the title instead of a configuration table.

To redeploy the Space, put this block at the top of the `README.md` in the
Hugging Face remote only, above the title, and push that remote. Do not put it
back in the GitHub README.

```yaml
---
title: Compass
emoji: 🌍
colorFrom: gray
colorTo: green
sdk: docker
app_port: 7860
pinned: false
license: apache-2.0
short_description: Ask your documents in plain language and get answers.
---
```

`app_port: 7860` must match the port the container listens on (the `Dockerfile`
exposes 7860). The `license` line matches the `LICENSE` file in this
repository. Nothing in the `Dockerfile`, the CI workflow, the compose file or the
scripts reads this block.
