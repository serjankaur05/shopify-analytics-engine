namespace ShopifyCopilot;

/// <summary>Settings read from environment variables, so no keys live in the code.</summary>
public sealed record CopilotConfig(
    string OpenAIEndpoint,
    string ChatDeployment,
    string EmbeddingDeployment,
    string SearchEndpoint,
    string SearchIndex,
    string? SearchKey,
    string Python,
    string AgentDir,
    string DuckDbPath)
{
    public static readonly string[] Required =
    [
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_CHAT_DEPLOYMENT",
        "AZURE_OPENAI_EMBED_DEPLOYMENT",
        "AZURE_SEARCH_ENDPOINT",
    ];

    /// <summary>Builds the config, or returns the names of the variables that are missing.</summary>
    public static (CopilotConfig? Config, IReadOnlyList<string> Missing) FromEnvironment(Func<string, string?> get)
    {
        var missing = Required.Where(k => string.IsNullOrWhiteSpace(get(k))).ToList();
        if (missing.Count > 0)
        {
            return (null, missing);
        }

        var config = new CopilotConfig(
            OpenAIEndpoint: get("AZURE_OPENAI_ENDPOINT")!,
            ChatDeployment: get("AZURE_OPENAI_CHAT_DEPLOYMENT")!,
            EmbeddingDeployment: get("AZURE_OPENAI_EMBED_DEPLOYMENT")!,
            SearchEndpoint: get("AZURE_SEARCH_ENDPOINT")!,
            SearchIndex: Blank(get("AZURE_SEARCH_INDEX")) ?? "shopify-knowledge",
            SearchKey: Blank(get("AZURE_SEARCH_KEY")),
            Python: Blank(get("MCP_PYTHON")) ?? "python",
            AgentDir: Blank(get("AGENT_DIR")) ?? Path.Combine("..", "agent"),
            DuckDbPath: Blank(get("DUCKDB_PATH")) ?? "warehouse.duckdb");
        return (config, missing);
    }

    private static string? Blank(string? value) => string.IsNullOrWhiteSpace(value) ? null : value;
}
