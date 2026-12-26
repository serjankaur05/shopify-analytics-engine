using Microsoft.Agents.AI;
using Microsoft.Extensions.AI;
using OpenAI.Chat;

namespace ShopifyCopilot;

/// <summary>
/// Planner/worker setup: a planner agent breaks the question down and calls two
/// worker agents as tools. The SQL analyst works the warehouse through the MCP
/// server; the docs researcher looks up definitions in Azure AI Search.
/// </summary>
public static class CopilotAgents
{
    public const string SqlInstructions =
        "You are a SQL analyst for a UK online gift retailer (Online Retail II data, money in GBP). " +
        "Use list_tables and describe_table before writing SQL. Write one DuckDB SELECT at a time with run_sql. " +
        "If run_sql returns an error, read the hint, fix the query and try again. " +
        "If a query is blocked, answer with aggregates instead of individual customers. " +
        "Reply with the number(s) and the SQL you used.";

    public const string DocsInstructions =
        "You look up business definitions in the knowledge base with search_docs. " +
        "Quote the definition you found and name the section. If nothing matches, say so; never guess.";

    public const string PlannerInstructions =
        "You are the Shopify Ops Copilot. Plan before you answer. " +
        "If the question uses a business term (revenue, AOV, VIP, churn, segments), first ask docs_researcher for the definition. " +
        "Then ask sql_analyst for the numbers, passing on the definition. " +
        "Combine the results into a short, plain answer with the figures and one line on how they were computed. " +
        "Never invent numbers; every figure must come from sql_analyst.";

    public static AIAgent Build(ChatClient chat, IList<AITool> sqlTools, DocsSearch docs)
    {
        AIAgent sqlAnalyst = chat.AsAIAgent(
            name: "sql_analyst",
            description: "Answers questions that need numbers from the Shopify warehouse.",
            instructions: SqlInstructions,
            tools: sqlTools);

        AIAgent docsResearcher = chat.AsAIAgent(
            name: "docs_researcher",
            description: "Looks up business definitions and data-quality notes.",
            instructions: DocsInstructions,
            tools: [AIFunctionFactory.Create(docs.SearchDocs, name: "search_docs")]);

        return chat.AsAIAgent(
            name: "planner",
            instructions: PlannerInstructions,
            tools: [sqlAnalyst.AsAIFunction(), docsResearcher.AsAIFunction()]);
    }
}
