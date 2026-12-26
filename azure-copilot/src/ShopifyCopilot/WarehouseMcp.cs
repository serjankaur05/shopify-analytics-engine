using ModelContextProtocol.Client;

namespace ShopifyCopilot;

/// <summary>Starts the existing Python MCP server (agent/shopify_agent/server.py) over stdio.</summary>
public static class WarehouseMcp
{
    public static Task<McpClient> ConnectAsync(string python, string agentDir, string duckDbPath, CancellationToken ct = default)
    {
        var transport = new StdioClientTransport(new StdioClientTransportOptions
        {
            Name = "shopify-warehouse",
            Command = python,
            Arguments = ["-m", "shopify_agent.server"],
            WorkingDirectory = agentDir,
            EnvironmentVariables = new Dictionary<string, string?>
            {
                ["DUCKDB_PATH"] = Path.GetFullPath(duckDbPath),
                ["AGENT_ROLE"] = "analyst",
            },
        });
        return McpClient.CreateAsync(transport, cancellationToken: ct);
    }
}
