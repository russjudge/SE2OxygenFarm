using Keen.Game2.Simulation.GameSystems.Physicss;
using Keen.VRage.Core.Game.GameSystems.SpaceProbe;
using Keen.VRage.Core.Game.GameSystems.Sun;
using Keen.VRage.Core.Game.Data;
using Keen.VRage.Core.Game.Extensions;
using Keen.VRage.Core.Game.Systems;
using Keen.VRage.Core;
using Keen.VRage.Library.Mathematics;
using Keen.VRage.Library.Threading;
using Keen.VRage.Voxels.Components;
using SE2Core;

namespace SE2OxygenFarm.Game;

/// <summary>
/// Whether the sun shines on a farm (server side). It asks what the game asks for a solar panel: is a planet between here
/// and the sun, and if not, does anything else stand in the way. One of three points of the tube each time; one in the
/// sun is enough.
/// </summary>
internal sealed class SunWatch
{
    private const int LookEvery = 40;     // ticks between two looks of a farm

    private readonly ISun? _sun;
    private readonly ISpaceProbeSystem? _probe;
    private readonly PlanetTrackerSessionComponent? _planets;
    private int _told;
    private bool _complained;

    public SunWatch(Session server)
    {
        var parts = server.SessionComponents.Components;
        _sun = parts.OfType<ISun>().FirstOrDefault();
        _probe = parts.OfType<ISpaceProbeSystem>().FirstOrDefault();
        _planets = parts.OfType<PlanetTrackerSessionComponent>().FirstOrDefault();
        Log.Write(_sun == null ? "This world has no sun: the farms can't make oxygen." : $"Watching the sun{(_probe == null ? "; what stands in its way can't be checked" : "")}{(_planets == null ? "; planets not tracked" : "")}.");
    }

    /// <summary>Every tick for every farm; does something only when it is this farm's turn.</summary>
    public void Look(ServerFarm farm, long tick, int number)
    {
        if (farm.Asked is { } asked)
        {
            if (!asked.IsCompleted)
                return;
            farm.Asked = null;
            try
            {
                if (asked.TryGetResult(out bool blocked))
                    Saw(farm, farm.AskedPoint, !blocked, blocked ? "something is in the way" : "nothing in the way");
            }
            catch (Exception e)
            {
                Complain(e);
            }
        }
        // a farm that was just built or loaded looks at all its points at once, one after the other
        if (_sun == null || farm.Looked >= Sunlight.Points && (tick + number * 7) % LookEvery != 0)
            return;
        int point = farm.AskedPoint = (farm.AskedPoint + 1) % Sunlight.Points;
        var toSun = -_sun.GetSunNormal();
        var place = farm.Block.Entity.Data.GetWorldTransform();
        var from = WorldTransform.Transform(Sunlight.Start(point, Vector3.Transform(toSun, Quaternion.Inverse(place.Orientation))), in place);
        if (BehindPlanet(from, toSun))
            Saw(farm, point, false, "a planet is in the way: night");
        else if (_probe == null)
            Saw(farm, point, true, "not checked further");
        else
            try
            {
                farm.Asked = _probe.QueryAnyAsync(new RayD(in from, (Vector3D)toSun), Sunlight.Near, Sunlight.Middle, Sunlight.Far);
            }
            catch (Exception e)
            {
                Complain(e);
            }
    }

    private void Saw(ServerFarm farm, int point, bool sun, string why)
    {
        farm.Looked++;
        farm.SunOn = sun ? farm.SunOn | 1 << point : farm.SunOn & ~(1 << point);
        // not before all points were seen: a farm in the shade would work for a moment, or one in the sun stop
        if (farm.Looked < Sunlight.Points)
            return;
        bool sunny = farm.SunOn != 0;
        if (_told < 40 && (sunny != farm.Sunny || farm.Looked == Sunlight.Points))
        {
            _told++;
            Log.Write($"A farm is {(sunny ? "in the sun" : "without sun")} ({why}).{(_told == 40 ? " No more of these lines in this world." : "")}");
        }
        farm.Sunny = sunny;
    }

    private bool BehindPlanet(Vector3D from, Vector3 toSun)
    {
        if (_planets == null)
            return false;
        var ray = new RayD(in from, (Vector3D)toSun);
        foreach (var p in _planets.Planets)
        {
            var at = p.Transform.Position;
            if (ray.Intersects(new BoundingSphereD(in at, p.Component.Radius)) is { } far && far <= Sunlight.Planets)
                return true;
        }
        return false;
    }

    /// <summary>The last answer stays.</summary>
    private void Complain(Exception e)
    {
        if (!_complained)
            Log.Write($"Looking for the sun failed: {e}");
        _complained = true;
    }
}
