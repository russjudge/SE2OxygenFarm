using System.Text.Json;

namespace SE2OxygenFarm;

/// <summary>Numbers to play with while the game runs: tuning.json beside the DLL, read again when it changes.</summary>
public sealed record Tuning
{
    /// <summary>What one farm makes, as a share of the oxygen one player uses.</summary>
    public double ShareOfPlayer { get; init; } = 0.4;
    /// <summary>For trying things out: 100 makes a farm fill its tanks a hundred times faster.</summary>
    public double SpeedUp { get; init; } = 1;
    /// <summary>How fast the kelp sways and the bubbles rise.</summary>
    public double AnimationSpeed { get; init; } = 1;

    public static volatile Tuning Current = new();
    private static DateTime _read;

    /// <summary>What to log, if the file changed.</summary>
    public static string? Refresh(string file)
    {
        try
        {
            var at = File.Exists(file) ? File.GetLastWriteTimeUtc(file) : default;
            if (at == _read)
                return null;
            _read = at;
            if (at == default)
            {
                Current = new Tuning();
                return "tuning.json is gone; back to the built-in numbers.";
            }
            var t = JsonSerializer.Deserialize<Tuning>(File.ReadAllText(file), new JsonSerializerOptions { PropertyNameCaseInsensitive = true, ReadCommentHandling = JsonCommentHandling.Skip, AllowTrailingCommas = true }) ?? new Tuning();
            if (!(t.ShareOfPlayer is > 0 and <= 1000 && t.SpeedUp is > 0 and <= 100_000 && t.AnimationSpeed is >= 0 and <= 20))
                return "tuning.json holds a number that makes no sense; keeping the previous ones.";
            Current = t;
            return $"Tuning: {t}";
        }
        catch (Exception e) when (e is IOException or JsonException or UnauthorizedAccessException)
        {
            return $"tuning.json can't be read, keeping the previous numbers: {e.Message}";
        }
    }
}
