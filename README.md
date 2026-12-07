# Cobalt Lantern

One-shot Python job that turns OptiSigns Help Center articles into Markdown and syncs changed content to an OpenAI Vector Store. The test's former Assistants flow is implemented with the current Responses API and `file_search`.

## Local setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.sample .env
# Put your OpenAI key in .env; do not commit that file.
.venv/bin/python main.py --scrape-only
.venv/bin/python main.py
.venv/bin/python main.py --ask "How do I add a YouTube video?"
```

The job reads the public Zendesk Help Center API, keeps at least 30 recent articles plus the YouTube/playlist examples, and saves `articles/<id>.md`. It retains headings, relative links, code blocks, and an `Article URL:` line. Each article is split at paragraph boundaries into chunks of at most 3,500 `o200k_base` tokens. Each chunk is uploaded through the Files API and indexed with a 4,096-token static chunk size and zero overlap. The log reports completed files/chunks; `article_id` and SHA-256 attributes in the Vector Store let later runs skip unchanged content without local state.

## Docker and daily run

```bash
docker build -t cobalt-lantern .
docker run --rm -e API_KEY=... cobalt-lantern
```

Render Cron Job: Docker image from this repo, schedule `0 2 * * *` (daily at 02:00 UTC), with `API_KEY` as a secret environment variable. Each run exits after printing `added`, `updated`, `skipped`, `files_indexed`, and `chunks_indexed`.

Job logs and the cited-answer screenshot will be linked here after the first live run.
