using Keen.VRage.Library.Mathematics;

namespace SE2OxygenFarm;

/// <summary>Where on the farm sunlight is looked for: at three heights of the tube. Metres, in the block's own space.</summary>
public static class Sunlight
{
    public const int Points = 3;
    /// <summary>Like the game's solar panels: this far with falling precision, and planets much further.</summary>
    public const float Near = 500, Middle = 1500, Far = 3000;
    public const double Planets = 1_500_000;

    private static readonly float[] Heights = [1.95f, 3.7f, 5.5f];
    private static readonly Vector3 Min = new(-1.125f, -1.125f, -1.125f), Max = new(1.375f, 6.375f, 1.375f);

    /// <summary>Where the line from the middle of the tube to the sun leaves the farm's own space, so that the farm never shades itself.</summary>
    public static Vector3 Start(int point, Vector3 toSun)
    {
        var from = new Vector3(0.125f, Heights[point], 0.125f);
        float way = float.MaxValue;
        Leave(from.X, toSun.X, Min.X, Max.X, ref way);
        Leave(from.Y, toSun.Y, Min.Y, Max.Y, ref way);
        Leave(from.Z, toSun.Z, Min.Z, Max.Z, ref way);
        return way == float.MaxValue ? from : from + toSun * (way + 0.02f);
    }

    private static void Leave(float at, float direction, float min, float max, ref float way)
    {
        if (Math.Abs(direction) > 1e-5f)
            way = Math.Min(way, ((direction > 0 ? max : min) - at) / direction);
    }
}
