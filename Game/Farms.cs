using System.Reflection;
using Keen.Game2.Simulation.GameSystems.EntityConfigurators;
using Keen.Game2.Simulation.WorldObjects.CubeBlocks;
using Keen.VRage.Core.Game.Systems;
using Keen.VRage.DCS.Accessors;
using SE2Core;

namespace SE2OxygenFarm.Game;

/// <summary>One farm on the server, with the little entity that puts its oxygen into the conveyors.</summary>
internal sealed class ServerFarm(PowerableBlockComponent block)
{
    public readonly PowerableBlockComponent Block = block;
    public DEntityContext Source;
    public bool HasSource;
    /// <summary>The world its source was made in.</summary>
    public Session? Home;
    /// <summary>Litres a second it offers now; 0 is none.</summary>
    public double Offers;

    /// <summary>Does the sun shine on it? Set by SunWatch, with what it needs in between: how many looks so far, which
    /// points were in the sun, and the question that is still open.</summary>
    public bool Sunny;
    public int Looked, SunOn, AskedPoint;
    public Keen.VRage.Library.Threading.Task<bool>? Asked;
}

/// <summary>The farms that are in the world, one list for the server's blocks and one for the client's.</summary>
internal static class Farms
{
    private static readonly object Gate = new();
    private static readonly Dictionary<PowerableBlockComponent, ServerFarm> OnServer = new();
    private static readonly HashSet<PowerableBlockComponent> OnClient = new();
    private static volatile ServerFarm[] _server = [];
    private static volatile PowerableBlockComponent[] _client = [];
    private static FieldInfo? _side;

    public static ServerFarm[] Server => _server;
    public static PowerableBlockComponent[] Client => _client;
    public static bool Any => _server.Length + _client.Length > 0;

    public static void Declare(Feature f) => _side = f.NeedField(typeof(PowerableBlockComponent), "_serverInfoProvider");

    private static bool IsServer(PowerableBlockComponent block) => _side!.GetValue(block) is ServerInfoProvider { IsServer: true };

    public static void Added(PowerableBlockComponent block)
    {
        bool server = IsServer(block);
        lock (Gate)
        {
            if (server)
            {
                OnServer[block] = new ServerFarm(block);
                _server = [.. OnServer.Values];
            }
            else
            {
                OnClient.Add(block);
                _client = [.. OnClient];
            }
        }
    }

    /// <summary>Just before the game takes the block out of the scene: while its ship is still there to be told.</summary>
    public static void Removed(PowerableBlockComponent block)
    {
        lock (Gate)
        {
            if (OnServer.Remove(block, out var farm))
            {
                _server = [.. OnServer.Values];
                if (farm.HasSource)
                    farm.Home?.MarkEntityForClose(farm.Source);
                farm.HasSource = false;
            }
            else if (OnClient.Remove(block))
                _client = [.. OnClient];
        }
    }

    /// <summary>The oxygen feature switched itself off: no farm may go on making oxygen, and nothing tells us of removed blocks any more.</summary>
    public static void Stop()
    {
        lock (Gate)
        {
            foreach (var farm in OnServer.Values)
                if (farm.HasSource)
                {
                    farm.HasSource = false;
                    farm.Home?.MarkEntityForClose(farm.Source);
                }
            OnServer.Clear();
            OnClient.Clear();
            _server = [];
            _client = [];
        }
    }

    public static ServerFarm? Find(PowerableBlockComponent block)
    {
        lock (Gate)
            return OnServer.GetValueOrDefault(block);
    }
}
