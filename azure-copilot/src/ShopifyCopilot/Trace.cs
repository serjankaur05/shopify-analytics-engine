namespace ShopifyCopilot;

/// <summary>Prints each step the agents take, in grey, so you can see how an answer was built.</summary>
public static class Trace
{
    public static bool Enabled { get; set; } = true;

    public static void Step(string who, string detail)
    {
        if (!Enabled)
        {
            return;
        }

        var previous = Console.ForegroundColor;
        Console.ForegroundColor = ConsoleColor.DarkGray;
        Console.WriteLine($"  [{who}] {OneLine(detail)}");
        Console.ForegroundColor = previous;
    }

    public static string OneLine(string text, int max = 160)
    {
        var flat = string.Join(' ', text.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
        return flat.Length <= max ? flat : flat[..(max - 3)] + "...";
    }
}
