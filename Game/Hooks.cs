using Keen.Game2.Client.UI.TerminalScreen.ControlPanel.Views;
using Keen.Game2.Simulation.WorldObjects.CubeBlocks;
using Keen.VRage.Core;
using Keen.VRage.DCS.Scenes;
using Keen.VRage.Library.Utils;
using SE2Core;

namespace SE2OxygenFarm.Game;

/// <summary>
/// The plugin's features and every game hook/member each one needs. SE2Core checks everything exists before
/// patching, then patches only complete features (one ON/OFF log line each).
///
///   Block  - the Oxygen Farm, added to the game's world definitions as they load.
///   Oxygen - which farms are in the world, and the server tick that lets those with power make oxygen.
///   Kelp   - the client tick that draws and moves what is inside the tube.
///   Panel  - what the selected farm is doing, on the terminal's Control page.
/// </summary>
[FeatureDeclarations]
internal static class Hooks
{
    public static Feature Block = null!, Oxygen = null!, Kelp = null!, Panel = null!;

    public static void Declare()
    {
        Block = Feature.Define("Oxygen Farm block", FarmBlock.Declare);
        Oxygen = Feature.Define("Oxygen from kelp", f =>
        {
            Farms.Declare(f);
            f.Postfix(typeof(PowerableBlockComponent), "OnAddedToScene", typeof(Hooks), nameof(AddedPostfix));
            f.Prefix(typeof(PowerableBlockComponent), "OnBeforeRemovedFromScene", typeof(Hooks), nameof(RemovedPrefix));
            f.Prefix(typeof(Scene), "Tick", typeof(Hooks), nameof(SceneTickPrefix));
        }, Block);
        Kelp = Feature.Define("Kelp in the tube", f => f.Postfix(typeof(Scene), "Tick", typeof(Hooks), nameof(SceneTickPostfix)), Oxygen);
        Panel = Feature.Define("Farm status on the Control page",
            f => f.Postfix(typeof(BlockControlsScreen), ".ctor", typeof(Hooks), nameof(BlockControlsPostfix)), Oxygen);
    }

    /// <summary>Engine thread, 1 Hz (called by the plugin's pump).</summary>
    public static void Tick()
    {
        if (!_watchingExit)
        {
            _watchingExit = true;
            Singleton<VRageCore>.Instance.OnApplicationExiting += OnExit;
        }
        var file = Path.Combine(Path.GetDirectoryName(typeof(Hooks).Assembly.Location) ?? AppContext.BaseDirectory, "tuning.json");
        if (Tuning.Refresh(file) is { } news)
            Log.Write(news);
        if (!Oxygen.On && Farms.Any)
            Farms.Stop();
        if (Sessions.Server == null || !Oxygen.On)
            OxygenServer.Leave();
        if (Sessions.Client == null || !Kelp.On)
            KelpView.Leave();
    }

    private static bool _watchingExit;

    /// <summary>The game's own announcement that it quits, before it takes anything apart. Must never stop it from quitting.</summary>
    private static void OnExit()
    {
        try { KelpView.Exit(); }
        catch (Exception e) { Log.Write($"Cleaning up at exit failed: {e.Message}"); }
    }

    /// <summary>Every powered block of the client and the server passes here, so these two only compare a GUID.</summary>
    private static void AddedPostfix(PowerableBlockComponent __instance)
    {
        if (__instance.Definition is { } d && FarmBlock.IsFarm(d.Guid))
            Farms.Added(__instance);
    }

    private static void RemovedPrefix(PowerableBlockComponent __instance)
    {
        if (__instance.Definition is { } d && FarmBlock.IsFarm(d.Guid))
            Farms.Removed(__instance);
    }

    /// <summary>Every scene tick (client, server and others). Must stay cheap for scenes that aren't ours.</summary>
    private static void SceneTickPrefix(Scene __instance)
    {
        var server = Sessions.Server;
        if (server != null && ReferenceEquals(__instance, server.Scene))
            Oxygen.Run(() => OxygenServer.Tick(server));
    }

    private static void SceneTickPostfix(Scene __instance)
    {
        var client = Sessions.Client;
        if (client != null && ReferenceEquals(__instance, client.Scene))
            Kelp.Run(() => KelpView.Tick(client));
    }

    private static void BlockControlsPostfix(BlockControlsScreen __instance) => Panel.Run(() => FarmPanel.AddTo(__instance));
}
