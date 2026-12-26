using ShopifyCopilot;
using Xunit;

public class CopilotConfigTests
{
    private static Func<string, string?> Env(Dictionary<string, string> values) =>
        key => values.TryGetValue(key, out var v) ? v : null;

    [Fact]
    public void Reports_every_missing_required_variable()
    {
        var (config, missing) = CopilotConfig.FromEnvironment(Env(new() { ["AZURE_OPENAI_ENDPOINT"] = "https://x" }));
        Assert.Null(config);
        Assert.Equal(["AZURE_OPENAI_CHAT_DEPLOYMENT", "AZURE_OPENAI_EMBED_DEPLOYMENT", "AZURE_SEARCH_ENDPOINT"], missing);
    }

    [Fact]
    public void Fills_defaults_for_optional_settings()
    {
        var (config, missing) = CopilotConfig.FromEnvironment(Env(new()
        {
            ["AZURE_OPENAI_ENDPOINT"] = "https://aoai",
            ["AZURE_OPENAI_CHAT_DEPLOYMENT"] = "gpt-4o-mini",
            ["AZURE_OPENAI_EMBED_DEPLOYMENT"] = "text-embedding-3-small",
            ["AZURE_SEARCH_ENDPOINT"] = "https://search",
            ["AZURE_SEARCH_KEY"] = " ",
        }));
        Assert.Empty(missing);
        Assert.NotNull(config);
        Assert.Equal("shopify-knowledge", config!.SearchIndex);
        Assert.Null(config.SearchKey); // blank key means "use your Azure login"
        Assert.Equal("python", config.Python);
    }
}

public class DocsSearchFormatTests
{
    [Fact]
    public void Numbers_sections_so_the_agent_can_cite_them()
    {
        var text = DocsSearch.Format([new("Revenue", "Revenue is quantity x price.\n", 2.1), new("AOV", "Revenue / orders", 1.4)]);
        Assert.Equal("[1] Revenue\nRevenue is quantity x price.\n\n[2] AOV\nRevenue / orders", text);
    }

    [Fact]
    public void Says_so_when_nothing_matches() =>
        Assert.Equal("No matching sections.", DocsSearch.Format([]));
}
