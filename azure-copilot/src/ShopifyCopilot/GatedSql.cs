using System.ComponentModel;
using ModelContextProtocol.Client;
using ModelContextProtocol.Protocol;

namespace ShopifyCopilot;

/// <summary>
/// Wraps the MCP server's run_sql tool with the approval gate. The Python MCP server
/// still applies its own read-only SQL guardrail, so this is a second, human check.
/// </summary>
public sealed class GatedSql(McpClient client, IApprover approver)
{
    public const string Declined =
        "BLOCKED: a reviewer declined this customer-level query. Answer with aggregates instead.";

    [Description("Run one read-only DuckDB SELECT on the Shopify warehouse. " +
                 "Queries that return individual customers need a person's approval first.")]
    public async Task<string> RunSql([Description("A single SELECT statement")] string sql)
    {
        if (ApprovalGate.NeedsApproval(sql) && !await approver.ApproveAsync(sql))
        {
            return Declined;
        }

        var result = await client.CallToolAsync("run_sql", new Dictionary<string, object?> { ["sql"] = sql });
        return McpText.Of(result);
    }
}

public static class McpText
{
    /// <summary>Joins the text blocks of an MCP tool result.</summary>
    public static string Of(CallToolResult result) =>
        string.Join("\n", result.Content.OfType<TextContentBlock>().Select(b => b.Text));
}
