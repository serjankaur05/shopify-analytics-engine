using Azure;
using Azure.AI.OpenAI;
using Azure.Identity;
using Azure.Search.Documents;
using Microsoft.Agents.AI;
using Microsoft.Extensions.AI;
using ShopifyCopilot;

var (config, missing) = CopilotConfig.FromEnvironment(Environment.GetEnvironmentVariable);
if (config is null)
{
    Console.Error.WriteLine("Missing environment variables: " + string.Join(", ", missing));
    Console.Error.WriteLine("See azure-copilot/README.txt for setup.");
    return 1;
}

// Signs in with your Azure CLI login (az login) or a managed identity; no keys in code.
var credential = new DefaultAzureCredential();

// Tools 1-3: the existing Python MCP server, with run_sql behind the approval gate.
await using var mcp = await WarehouseMcp.ConnectAsync(config.Python, config.AgentDir, config.DuckDbPath);
var mcpTools = await mcp.ListToolsAsync();
var sqlTools = new List<AITool>(mcpTools.Where(t => t.Name is "list_tables" or "describe_table"));
var gated = new GatedSql(mcp, new ConsoleApprover());
sqlTools.Add(AIFunctionFactory.Create(gated.RunSql, name: "run_sql"));

// Tool 4: hybrid search over the knowledge base in Azure AI Search.
var openai = new AzureOpenAIClient(new Uri(config.OpenAIEndpoint), credential);
var search = config.SearchKey is { } key
    ? new SearchClient(new Uri(config.SearchEndpoint), config.SearchIndex, new AzureKeyCredential(key))
    : new SearchClient(new Uri(config.SearchEndpoint), config.SearchIndex, credential);
var docs = new DocsSearch(search, openai.GetEmbeddingClient(config.EmbeddingDeployment));

AIAgent planner = CopilotAgents.Build(openai.GetChatClient(config.ChatDeployment), sqlTools, docs);
AgentSession session = await planner.CreateSessionAsync();

Console.WriteLine("Shopify Ops Copilot. Ask about orders, revenue or customers; type 'exit' to quit.");
while (true)
{
    Console.Write("\n> ");
    var question = Console.ReadLine();
    if (question is null || question.Trim().ToLowerInvariant() is "exit" or "quit")
    {
        break;
    }
    if (string.IsNullOrWhiteSpace(question))
    {
        continue;
    }

    try
    {
        Console.WriteLine(await planner.RunAsync(question, session));
    }
    catch (Exception e)
    {
        Console.Error.WriteLine("Error: " + e.Message);
    }
}

return 0;
