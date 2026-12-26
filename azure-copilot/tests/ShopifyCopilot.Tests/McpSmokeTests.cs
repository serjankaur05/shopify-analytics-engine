using ShopifyCopilot;
using Xunit;

/// <summary>
/// Starts the real Python MCP server and calls it from C#. Runs only when MCP_SMOKE=1
/// (CI builds the warehouse first); no Azure resources are needed.
/// </summary>
public class McpSmokeTests
{
    private static bool Enabled => Environment.GetEnvironmentVariable("MCP_SMOKE") == "1";

    [Fact]
    public async Task Csharp_client_lists_and_calls_the_python_mcp_tools()
    {
        if (!Enabled)
        {
            return;
        }

        var agentDir = Environment.GetEnvironmentVariable("AGENT_DIR")!;
        var duckDb = Environment.GetEnvironmentVariable("DUCKDB_PATH")!;
        await using var client = await WarehouseMcp.ConnectAsync("python", agentDir, duckDb);

        var names = (await client.ListToolsAsync()).Select(t => t.Name).ToHashSet();
        Assert.Superset(new HashSet<string> { "list_tables", "describe_table", "run_sql" }, names);

        var approver = new RecordingApprover(approve: false);
        var sql = new GatedSql(client, approver);

        var count = await sql.RunSql("select count(*) as n from marts.fct_orders");
        Assert.Contains("\"row_count\": 1", count);
        Assert.Empty(approver.Asked);

        var blocked = await sql.RunSql("select customer_id from marts.dim_customers limit 3");
        Assert.Equal(GatedSql.Declined, blocked);
        Assert.Single(approver.Asked);

        // The Python guardrail still rejects writes even with no approval needed.
        var write = await sql.RunSql("delete from marts.fct_orders");
        Assert.DoesNotContain("row_count", write);
    }

    private sealed class RecordingApprover(bool approve) : IApprover
    {
        public List<string> Asked { get; } = [];

        public Task<bool> ApproveAsync(string sql, CancellationToken cancellationToken = default)
        {
            Asked.Add(sql);
            return Task.FromResult(approve);
        }
    }
}
