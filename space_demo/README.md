---
title: AI RippleGuard
emoji: 🛡️
colorFrom: indigo
colorTo: purple
sdk: static
app_file: dist/index.html
short_description: Explore policy impacts with browser-side embeddings
models:
  - Xenova/all-MiniLM-L6-v2
---

# AI RippleGuard

Explore how a proposed policy change could affect related clauses, departments,
and workflows. The browser downloads the compact ONNX version of
`sentence-transformers/all-MiniLM-L6-v2` and runs semantic analysis locally.

The demo includes fictional sample policies and accepts additional clauses
pasted into the page. It performs semantic matching, entity overlap, dependency
graph traversal, severity scoring, and suggested follow-up actions.

No Python backend, database, or file upload is used. User-entered text stays in
the browser tab; the model files are downloaded from the public Hugging Face
model repository and cached by the browser. Do not enter confidential or
personal information.
