using System.Globalization;

namespace SE2OxygenFarm;

/// <summary>The farm's arithmetic and the words for it. Plain numbers, nothing of the game.</summary>
public static class Output
{
    /// <summary>Litres a second one farm makes, from what a player uses a second (1 litre fills 1% of a suit).</summary>
    public static double Rate(double playerUses, Tuning t) => playerUses * t.ShareOfPlayer * t.SpeedUp;

    /// <summary>What the panel says. making: litres a second that go somewhere now. tanks: how many are connected.</summary>
    public static FarmView Describe(bool built, bool enabled, bool supplied, bool sunny, double rate, double making, double playerUses, int tanks, double litres, double room)
    {
        string status = !built ? "Not fully built" : !enabled ? "Switched off" : !supplied ? "No power: no oxygen" : !sunny ? "No sunlight: no oxygen"
            : making > 0 ? $"Making {Number(making, 3)} L/s of oxygen, {Number(making / playerUses * 100, 0)}% of what one player breathes"
            : tanks == 0 ? "Ready, but there is no oxygen tank to fill"
            : litres >= room ? "Ready: the oxygen tanks are full" : "Ready: nothing is taking oxygen";
        string detail = tanks == 0 ? "No oxygen tank on this farm's conveyors. Connect the port on its underside."
            : $"{tanks} oxygen tank{(tanks == 1 ? "" : "s")} on its conveyors: {Number(litres, litres < 100 ? 2 : 0)} of {Number(room, 0)} L";
        if (tanks > 0 && making > 0 && litres < room)
            detail += $"\nThis farm alone would fill the rest in {Time((room - litres) / making)} of sunlight.";
        if (rate > 0)
            detail += $"\nMakes at most {Number(rate, 3)} L/s.";
        return new FarmView(status, detail);
    }

    public static string Time(double seconds) => seconds < 90 ? $"{Number(seconds, 0)} seconds" : seconds < 5400 ? $"{Number(seconds / 60, 0)} minutes"
        : seconds < 172800 ? $"{Number(seconds / 3600, 1)} hours" : $"{Number(seconds / 86400, 1)} days";

    private static string Number(double v, int digits) => v.ToString("#,0." + new string('#', digits), CultureInfo.InvariantCulture);
}
