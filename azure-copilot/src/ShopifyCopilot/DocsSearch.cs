using System.ComponentModel;
using Azure.Search.Documents;
using Azure.Search.Documents.Models;
using OpenAI.Embeddings;

namespace ShopifyCopilot;

public sealed record DocHit(string Title, string Content, double Score);

/// <summary>
/// Hybrid search over the knowledge base in Azure AI Search: keyword (BM25) and vector
/// similarity in one query. The query is embedded here with the same Azure OpenAI
/// embedding model the indexer used.
/// </summary>
public sealed class DocsSearch(SearchClient search, EmbeddingClient embeddings, int top = 3)
{
    public const string VectorField = "content_vector";

    [Description("Search the business knowledge base (metric definitions, customer segments, " +
                 "marketing audiences, data quality notes). Returns the closest sections.")]
    public async Task<string> SearchDocs([Description("What to look up")] string query)
    {
        Trace.Step("search_docs", query);
        OpenAIEmbedding embedding = await embeddings.GenerateEmbeddingAsync(query);

        var options = new SearchOptions
        {
            Size = top,
            VectorSearch = new VectorSearchOptions
            {
                Queries = { new VectorizedQuery(embedding.ToFloats()) { KNearestNeighborsCount = top, Fields = { VectorField } } },
            },
        };
        options.Select.Add("title");
        options.Select.Add("content");

        var response = await search.SearchAsync<SearchDocument>(query, options);
        var hits = new List<DocHit>();
        await foreach (var result in response.Value.GetResultsAsync())
        {
            hits.Add(new DocHit(
                result.Document.TryGetValue("title", out var t) ? t?.ToString() ?? "" : "",
                result.Document.TryGetValue("content", out var c) ? c?.ToString() ?? "" : "",
                result.Score ?? 0));
        }

        return Format(hits);
    }

    /// <summary>Numbered sections the agent can cite.</summary>
    public static string Format(IReadOnlyList<DocHit> hits) =>
        hits.Count == 0
            ? "No matching sections."
            : string.Join("\n\n", hits.Select((h, i) => $"[{i + 1}] {h.Title}\n{h.Content.Trim()}"));
}
