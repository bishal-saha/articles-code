# Data Exfiltration Through Agent Output

> Code for **[Data Exfiltration Through Agent Output: Markdown Images, Links and Egress Control](https://iambishal.com/articles/llm-data-exfiltration-agent-output)** on iambishal.com.
> Read the page first; this folder is its runnable companion. It is defensive code: it
> contains no payloads aimed at any real product.

| | |
|---|---|
| Type | Article |
| Tested with | Python 3.12 · markdown-it-py 4.3 · nh3 0.3.8 · last verified 2026-12-11 |
| Tests | `uv run pytest` |
| Keys | none |

## What's here

| File | What it shows |
|---|---|
| `guard/render.py` | Render model Markdown to HTML so an injected prompt can't send data out: images only from allowed hosts and without query strings, blocked links shown as text with their destination, raw HTML shown as text, nh3 as a second layer. |
| `guard/urls.py` | The one host check both paths use (https only, exact host, no user-info, default port). |
| `guard/egress.py` | A fetch tool for an agent that checks every hop, so a redirect from an allowed host can't carry the request elsewhere. |
| `guard/csp.py` | A Content-Security-Policy for the page that shows the output, so the browser enforces the same image and connection rules. |

## Run it

```bash
uv sync
uv run pytest
```

## Licence

MIT, see the repository's `LICENSE`.
