"""Scrape OptiSigns Help Center articles and sync changed Markdown to OpenAI."""

import argparse
import hashlib
import html
import io
import os
import re
from pathlib import Path
from urllib.parse import quote, unquote

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from markdownify import MarkdownConverter
from openai import OpenAI
import tiktoken


BASE_URL = "https://support.optisigns.com"
ARTICLES_URL = f"{BASE_URL}/api/v2/help_center/en-us/articles.json"
SEED_IDS = ("360051014713", "28295104605843")  # YouTube and playlist examples
ARTICLES_DIR = Path(__file__).parent / "articles"
STORE_NAME = "Cobalt Lantern Help Center"
SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""


def get_json(session, url, **params):
    response = session.get(url, params=params or None, timeout=30)
    response.raise_for_status()
    return response.json()


def load_articles(session, existing_ids=()):
    """Include recent articles, sample questions, and everything already indexed."""
    articles = {}
    page_url = ARTICLES_URL
    while page_url and len(articles) < 30:
        params = (
            {"per_page": 100, "sort_by": "updated_at", "sort_order": "desc"}
            if page_url == ARTICLES_URL else {}
        )
        page = get_json(session, page_url, **params)
        for article in page["articles"]:
            if article.get("body") and not article.get("draft"):
                articles[str(article["id"])] = article
                if len(articles) >= 30:
                    break
        page_url = page.get("next_page")

    for article_id in set(SEED_IDS) | set(existing_ids):
        if article_id not in articles:
            detail = get_json(
                session, f"{BASE_URL}/api/v2/help_center/en-us/articles/{article_id}.json"
            )["article"]
            if detail.get("body") and not detail.get("draft"):
                articles[article_id] = detail
    if len(articles) < 30:
        raise RuntimeError(f"Expected at least 30 articles, got {len(articles)}")
    return articles


class ArticleMarkdownConverter(MarkdownConverter):
    def convert_a(self, el, text, parent_tags):
        link = super().convert_a(el, text, parent_tags)
        name = el.get("name")
        if name in self.options["named_targets"]:
            return f'<a id="{html.escape(name)}"></a>{link}'
        return link


def to_markdown(article):
    soup = BeautifulSoup(article["body"], "html.parser")
    for tag in soup.select("nav, aside, script, style, form, button, [role=navigation]"):
        tag.decompose()
    heading_ids = {}
    heading_names = {}
    for heading in soup.find_all(re.compile(r"^h[1-6]$")):
        slug = re.sub(r"[^\w\s-]", "", heading.get_text(" ", strip=True).lower())
        if slug:
            slug = re.sub(r"\s+", "-", slug.strip())
            heading_names[re.sub(r"\W", "", slug)] = slug
        if heading.get("id"):
            heading_ids[heading["id"]] = slug
    named_targets = set()
    names = {tag["name"] for tag in soup.select("a[name]")}
    for link in soup.find_all("a", href=True):
        if link["href"].startswith("#"):
            anchor = link["href"][1:]
            normalized = re.sub(r"\W", "", link.get_text(" ", strip=True).lower())
            target = (
                heading_ids.get(anchor)
                or heading_names.get(re.sub(r"\W", "", anchor.lower()))
                or heading_names.get(normalized)
            )
            if target:
                link["href"] = f"#{target}"
            else:
                name = unquote(anchor) if unquote(anchor) in names else anchor
                if name in names:
                    named_targets.add(name)
                    link["href"] = "#" + quote(name, safe="")
    converter = ArticleMarkdownConverter(heading_style="ATX", bullets="-", named_targets=named_targets)
    body = converter.convert_soup(soup).strip()
    body = re.sub(r"\n{3,}", "\n\n", body)
    return f'# {article["title"]}\n\nArticle URL: {article["html_url"]}\n\n{body}\n'


def save_articles(articles):
    ARTICLES_DIR.mkdir(exist_ok=True)
    files = {}
    for article_id, article in articles.items():
        path = ARTICLES_DIR / f"{article_id}.md"
        content = to_markdown(article)
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            path.write_text(content, encoding="utf-8")
        files[article_id] = (path, hashlib.sha256(content.encode()).hexdigest())
    return files


def resolve_store_id(client):
    store_id = os.environ.get("VECTOR_STORE_ID")
    if store_id:
        return store_id
    for store in client.vector_stores.list():
        if store.name == STORE_NAME:
            return store.id
    store = client.vector_stores.create(name=STORE_NAME)
    print(f"created_vector_store={store.id}")
    return store.id


def indexed_files(client, store_id):
    by_article = {}
    for item in client.vector_stores.files.list(vector_store_id=store_id):
        article_id = (item.attributes or {}).get("article_id")
        if article_id:
            by_article.setdefault(str(article_id), []).append(item)
    return by_article


def chunks_for_index(content, encoding):
    title, url, body = content.split("\n\n", 2)
    header = f"{title}\n\n{url}\n\n"
    chunks = []
    current = header
    for block in re.split(r"\n{2,}", body.strip()):
        candidate = f"{current}{block}\n\n"
        if len(encoding.encode(candidate)) > 3500 and current != header:
            chunks.append(current.rstrip() + "\n")
            current = f"{header}{block}\n\n"
        else:
            current = candidate
        if len(encoding.encode(current)) > 3500:
            raise ValueError("A Markdown block is too large to index as one chunk")
    chunks.append(current.rstrip() + "\n")
    return chunks


def sync_files(client, store_id, files, existing):
    added = updated = skipped = 0
    chunks_indexed = 0
    encoding = tiktoken.get_encoding("o200k_base")
    for article_id, (path, digest) in files.items():
        old_files = existing.get(article_id, [])
        chunks = chunks_for_index(path.read_text(encoding="utf-8"), encoding)
        matching = [
            item for item in old_files
            if (item.attributes or {}).get("sha256") == digest
            and item.status == "completed"
        ]
        indexed_parts = {(item.attributes or {}).get("chunk_index") for item in matching}
        if len(matching) == len(old_files) == len(chunks) and indexed_parts == set(range(1, len(chunks) + 1)):
            skipped += 1
            continue

        for index, chunk in enumerate(chunks, start=1):
            uploaded = client.files.create(
                file=(f"{article_id}-{index:02}.md", io.BytesIO(chunk.encode()), "text/markdown"),
                purpose="assistants",
            )
            indexed = client.vector_stores.files.create_and_poll(
                vector_store_id=store_id,
                file_id=uploaded.id,
                attributes={"article_id": article_id, "sha256": digest, "chunk_index": index},
                chunking_strategy={
                    "type": "static",
                    "static": {"max_chunk_size_tokens": 4096, "chunk_overlap_tokens": 0},
                },
            )
            if indexed.status != "completed":
                raise RuntimeError(f"Indexing {path.name} chunk {index} ended with {indexed.status}")
            chunks_indexed += 1
        for old in old_files:
            client.vector_stores.files.delete(old.id, vector_store_id=store_id)
            client.files.delete(old.id)
        if old_files:
            updated += 1
        else:
            added += 1
        print(f"indexed={path.name} chunks={len(chunks)}")
    print(
        f"added={added} updated={updated} skipped={skipped} "
        f"files_indexed={chunks_indexed} chunks_indexed={chunks_indexed}"
    )


def ask(client, store_id, question):
    response = client.responses.create(
        model="gpt-6-luna",
        instructions=SYSTEM_PROMPT,
        input=question,
        tools=[{"type": "file_search", "vector_store_ids": [store_id]}],
        tool_choice="required",
    )
    print(response.output_text)


def main():
    load_dotenv(Path(__file__).parent / ".env")
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--scrape-only", action="store_true")
    mode.add_argument("--ask", metavar="QUESTION")
    args = parser.parse_args()

    client = None if args.scrape_only else OpenAI(
        api_key=os.environ.get("API_KEY") or os.environ.get("OPENAI_API_KEY")
    )
    if args.ask:
        ask(client, resolve_store_id(client), args.ask)
        return

    store_id = None if args.scrape_only else resolve_store_id(client)
    existing = {} if args.scrape_only else indexed_files(client, store_id)
    with requests.Session() as session:
        session.headers["User-Agent"] = "cobalt-lantern/1.0 (+support-article-sync)"
        articles = load_articles(session, existing)
    files = save_articles(articles)
    print(f"scraped={len(files)} markdown_files={len(files)}")

    if not args.scrape_only:
        sync_files(client, store_id, files, existing)


if __name__ == "__main__":
    main()
