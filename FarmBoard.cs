namespace SE2OxygenFarm;

/// <summary>What the terminal shows about one farm.</summary>
public sealed record FarmView(string Status, string Detail);

/// <summary>Between the terminal (UI thread) and the server's tick. Everything in it is replaced whole, never changed.</summary>
public static class FarmBoard
{
    /// <summary>Set by the UI: the ids the terminal gave the selected farms.</summary>
    public static volatile IReadOnlyList<object> Selected = Array.Empty<object>();
    /// <summary>The server's answer: the selected farms it knows.</summary>
    public static volatile IReadOnlyDictionary<object, FarmView> Found = new Dictionary<object, FarmView>();
}
