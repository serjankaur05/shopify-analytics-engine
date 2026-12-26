"""Load the agent's knowledge base into Azure AI Search for hybrid (keyword + vector) search.

Each "## " section of agent/knowledge/*.txt becomes one search document with its text
and an embedding from Azure OpenAI. The C# copilot embeds its question with the same
model and searches with both the words and the vector.

Usage:
  python index_docs.py            create or update the index and upload every section
  python index_docs.py --dry-run  print the sections without calling Azure

Environment:
  AZURE_SEARCH_ENDPOINT, AZURE_SEARCH_INDEX (default shopify-knowledge), AZURE_SEARCH_KEY (optional)
  AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_EMBED_DEPLOYMENT (e.g. text-embedding-3-small)
Without AZURE_SEARCH_KEY it signs in with your Azure login (az login).
"""
from __future__ import annotations

import argparse
import os
import re
from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).resolve().parents[2] / "agent" / "knowledge"
VECTOR_FIELD = "content_vector"
DIMENSIONS = {"text-embedding-3-small": 1536, "text-embedding-3-large": 3072, "text-embedding-ada-002": 1536}


def chunk_sections(text: str, source: str) -> list[dict]:
    """Split a knowledge file into one document per '## ' section."""
    docs, title, lines = [], None, []

    def flush():
        body = "\n".join(lines).strip()
        if title and body:
            key = re.sub(r"[^A-Za-z0-9_-]+", "-", f"{Path(source).stem}-{title}").strip("-").lower()
            docs.append({"id": key, "title": title, "content": body, "source": source})

    for line in text.splitlines():
        if line.startswith("## "):
            flush()
            title, lines = line[3:].strip(), []
        elif not line.startswith("# "):
            lines.append(line)
    flush()
    return docs


def load_sections(knowledge_dir: Path = KNOWLEDGE_DIR) -> list[dict]:
    sections = []
    for path in sorted(knowledge_dir.glob("*.txt")):
        sections.extend(chunk_sections(path.read_text(encoding="utf-8"), path.name))
    ids = [s["id"] for s in sections]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"duplicate section ids: {sorted(dupes)}")
    return sections


def index_definition(name: str, dimensions: int):
    """Index with searchable text fields and an HNSW vector field."""
    from azure.search.documents.indexes.models import (
        HnswAlgorithmConfiguration, SearchableField, SearchField, SearchFieldDataType,
        SearchIndex, SimpleField, VectorSearch, VectorSearchProfile,
    )
    fields = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True),
        SearchableField(name="title", type=SearchFieldDataType.String),
        SearchableField(name="content", type=SearchFieldDataType.String),
        SimpleField(name="source", type=SearchFieldDataType.String, filterable=True),
        SearchField(name=VECTOR_FIELD, type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                    searchable=True, vector_search_dimensions=dimensions,
                    vector_search_profile_name="default-profile"),
    ]
    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="hnsw")],
        profiles=[VectorSearchProfile(name="default-profile", algorithm_configuration_name="hnsw")],
    )
    return SearchIndex(name=name, fields=fields, vector_search=vector_search)


def _credential():
    key = os.environ.get("AZURE_SEARCH_KEY", "").strip()
    if key:
        from azure.core.credentials import AzureKeyCredential
        return AzureKeyCredential(key)
    from azure.identity import DefaultAzureCredential
    return DefaultAzureCredential()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    sections = load_sections()
    if args.dry_run:
        for s in sections:
            print(f"{s['id']}: {len(s['content'])} chars")
        print(f"{len(sections)} sections")
        return

    from azure.identity import DefaultAzureCredential, get_bearer_token_provider
    from azure.search.documents import SearchClient
    from azure.search.documents.indexes import SearchIndexClient
    from openai import AzureOpenAI

    endpoint = os.environ["AZURE_SEARCH_ENDPOINT"]
    index = os.environ.get("AZURE_SEARCH_INDEX", "shopify-knowledge")
    deployment = os.environ["AZURE_OPENAI_EMBED_DEPLOYMENT"]
    dims = DIMENSIONS.get(deployment, int(os.environ.get("EMBED_DIMENSIONS", "1536")))

    token = get_bearer_token_provider(DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default")
    aoai = AzureOpenAI(azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
                       azure_ad_token_provider=token, api_version="2024-10-21")
    vectors = aoai.embeddings.create(model=deployment, input=[f"{s['title']}\n{s['content']}" for s in sections])
    for s, item in zip(sections, vectors.data):
        s[VECTOR_FIELD] = item.embedding

    credential = _credential()
    SearchIndexClient(endpoint, credential).create_or_update_index(index_definition(index, dims))
    results = SearchClient(endpoint, index, credential).upload_documents(sections)
    failed = [r.key for r in results if not r.succeeded]
    print(f"Uploaded {len(sections) - len(failed)} of {len(sections)} sections to index '{index}'.")
    if failed:
        raise SystemExit(f"failed: {failed}")


if __name__ == "__main__":
    main()
