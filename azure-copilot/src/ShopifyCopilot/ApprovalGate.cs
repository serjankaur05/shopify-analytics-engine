using System.Text.RegularExpressions;

namespace ShopifyCopilot;

/// <summary>
/// Human-in-the-loop rule: a query that pulls out individual customers needs a person's
/// approval before it runs. Aggregates over the same tables (counts, sums, averages) do not.
/// </summary>
public static partial class ApprovalGate
{
    // Tables with one row per customer.
    public static readonly string[] CustomerTables =
    [
        "marts.dim_customers",
        "marts.customer_rfm",
        "marts.marketing_audiences",
    ];

    public static bool NeedsApproval(string sql)
    {
        if (string.IsNullOrWhiteSpace(sql))
        {
            return false;
        }

        var touchesCustomers = CustomerTables.Any(t => sql.Contains(t, StringComparison.OrdinalIgnoreCase));
        return touchesCustomers && ReturnsIndividualCustomers(sql);
    }

    /// <summary>True when the outer SELECT lists customer IDs or uses SELECT *.</summary>
    public static bool ReturnsIndividualCustomers(string sql)
    {
        var match = SelectList().Match(sql);
        if (!match.Success)
        {
            return true; // can't tell, so ask
        }

        var columns = match.Groups["cols"].Value;
        return columns.Contains("customer_id", StringComparison.OrdinalIgnoreCase)
            || StarColumn().IsMatch(columns);
    }

    [GeneratedRegex(@"^\s*select\s+(?<cols>.*?)\s+from\s", RegexOptions.IgnoreCase | RegexOptions.Singleline)]
    private static partial Regex SelectList();

    [GeneratedRegex(@"(^|,)\s*(\w+\.)?\*\s*(,|$)")]
    private static partial Regex StarColumn();
}

/// <summary>Asks a person to approve a query.</summary>
public interface IApprover
{
    Task<bool> ApproveAsync(string sql, CancellationToken cancellationToken = default);
}

/// <summary>Asks in the terminal.</summary>
public sealed class ConsoleApprover : IApprover
{
    public Task<bool> ApproveAsync(string sql, CancellationToken cancellationToken = default)
    {
        Console.WriteLine();
        Console.WriteLine("This query returns individual customers and needs your approval:");
        Console.WriteLine("  " + sql.Trim());
        Console.Write("Run it? [y/N] ");
        var answer = Console.ReadLine()?.Trim();
        return Task.FromResult(string.Equals(answer, "y", StringComparison.OrdinalIgnoreCase)
            || string.Equals(answer, "yes", StringComparison.OrdinalIgnoreCase));
    }
}
