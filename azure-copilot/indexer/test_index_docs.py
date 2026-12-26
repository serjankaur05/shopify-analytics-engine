from index_docs import VECTOR_FIELD, chunk_sections, index_definition, load_sections


def test_each_section_becomes_one_document():
    text = "# Business metrics\n\n## Revenue\nSum of quantity x price.\n\n## Average order value (AOV)\nRevenue / orders.\n"
    docs = chunk_sections(text, "metrics.txt")
    assert [d["title"] for d in docs] == ["Revenue", "Average order value (AOV)"]
    assert docs[0]["content"] == "Sum of quantity x price."
    assert docs[1]["id"] == "metrics-average-order-value-aov"  # key-safe for Azure AI Search
    assert all(d["source"] == "metrics.txt" for d in docs)


def test_empty_sections_and_file_title_are_skipped():
    docs = chunk_sections("# Title only\n## Empty\n\n## Kept\ntext\n", "x.txt")
    assert [d["title"] for d in docs] == ["Kept"]


def test_real_knowledge_base_loads_with_unique_ids():
    sections = load_sections()
    assert len(sections) >= 10
    assert len({s["id"] for s in sections}) == len(sections)


def test_index_has_key_text_and_vector_fields():
    index = index_definition("shopify-knowledge", 1536)
    fields = {f.name: f for f in index.fields}
    assert fields["id"].key
    assert fields[VECTOR_FIELD].vector_search_dimensions == 1536
    assert index.vector_search.profiles[0].algorithm_configuration_name == "hnsw"
