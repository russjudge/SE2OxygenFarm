using System.Diagnostics;
using Keen.Game2.Simulation.WorldObjects.CubeBlocks;
using Keen.VRage.Core;
using Keen.VRage.Core.EngineComponents;
using Keen.VRage.Core.Game.Systems;
using Keen.VRage.Core.Render;
using Keen.VRage.Core.Game.Data;
using Keen.VRage.Core.Game.Extensions;
using Keen.VRage.DCS.Components;
using Keen.VRage.DCS.CoreData;
using Keen.VRage.Library.Filesystem;
using Keen.VRage.Library.Mathematics;
using Keen.VRage.Library.Memory;
using Keen.VRage.Library.Utils;
using Keen.VRage.Render.Contracts;
using Keen.VRage.Render.Data;
using Keen.VRage.Render.EngineComponents;
using SE2Core;

namespace SE2OxygenFarm.Game;

/// <summary>
/// What is inside the tube: sand, swaying kelp, rising bubbles and the lamps. The block itself is drawn by the game; this
/// is a model of its own because it moves. With power the lamps are lit and the bubbles rise; without, the lamps are dark
/// and the kelp hangs almost still.
/// </summary>
internal static class KelpView
{
    private const float ChangeSeconds = 2.5f;     // from still to moving
    private const int EveryTickFor = 30;          // more farms than this take turns moving their kelp

    private sealed class Shown
    {
        public RootEntity Root;
        public ModelEntity Model;
        public bool Lit, Seen;
        public double Time;
        public float Rest;                        // 0 = growing, 1 = at rest
    }

    private static readonly Dictionary<PowerableBlockComponent, Shown> All = new();
    private static KelpClip? _clip;
    private static Session? _client;
    private static long _last, _tick;
    private static bool _said, _exiting;

    public static void Tick(Session client)
    {
        if (_exiting)
            return;
        if (!ReferenceEquals(client, _client))
            Leave();
        _client = client;
        long now = Stopwatch.GetTimestamp();
        float dt = _last == 0 ? 0 : Math.Clamp((float)(now - _last) / Stopwatch.Frequency, 0, .25f);
        _last = now;
        _tick++;

        var farms = Farms.Client;
        if (farms.Length == 0 && All.Count == 0)
            return;
        foreach (var s in All.Values)
            s.Seen = false;
        int turns = 1 + farms.Length / EveryTickFor, i = 0;
        foreach (var block in farms)
        {
            i++;
            if (!ReferenceEquals(block.Entity.Scene, client.Scene) || !block.Functional || !Alive(block.Entity))
                continue;
            bool lit = block.Enabled && block.Supplied;
            if (!All.TryGetValue(block, out var s))
                All[block] = s = Make(block, lit, i);
            else if (s.Lit != lit)
            {
                s.Model.Dispose();
                s.Model = Model(s.Root, lit);
                s.Lit = lit;
            }
            s.Seen = true;
            s.Root.UpdateTransform(block.Entity.Data.GetWorldTransform());
            s.Time += dt * Tuning.Current.AnimationSpeed;
            s.Rest = Math.Clamp(s.Rest + (lit ? -dt : dt) / ChangeSeconds, 0, 1);
            if ((_tick + i) % turns == 0)
                Pose(s);
        }
        List<PowerableBlockComponent>? gone = null;
        foreach (var (block, s) in All)
            if (!s.Seen)
                (gone ??= new()).Add(block);
        if (gone != null)
            foreach (var block in gone)
            {
                Remove(All[block]);
                All.Remove(block);
            }
    }

    private static bool Alive(Entity e) => e.CompositionData != null && e.Data.Scene is { } scene && scene.IsEntityAlive(e.DEntity) && !e.Data.Has<StagingTag>();

    private static Shown Make(PowerableBlockComponent block, bool lit, int number)
    {
        _clip ??= KelpClip.Read(Path.Combine(FarmBlock.Folder, "OxygenFarmLife.anim"));
        var s = new Shown { Lit = lit, Rest = lit ? 0 : 1, Time = number * 3.7 };     // neighbours don't sway in step
        s.Root = RenderEngineComponent.Instance.RenderContracts.CreateRootEntity("Oxygen Farm", block.Entity.Data.GetWorldTransform());
        s.Model = Model(s.Root, lit);
        Pose(s);
        if (!_said)
        {
            _said = true;
            Log.Write($"First kelp drawn: {_clip.Bones} bones, {(lit ? "lit" : "dark")}.");
        }
        return s;
    }

    private static ModelEntity Model(RootEntity root, bool lit)
    {
        Guid model = FarmBlock.Life(lit);
        return RenderEngineComponent.Instance.RenderContracts.CreateModelEntity("Oxygen Farm kelp", new ResourceHandle(in model), RelativeTransform.Identity, root, RenderFlags.Visible);
    }

    private static void Pose(Shown s)
    {
        // The renderer takes the buffer over and gives it back to the pool itself.
        var bones = Keen.VRage.Library.Memory.Buffer.CreateCleared<Matrix>(_clip!.Bones, Allocator.Pool);
        float ease = s.Rest * s.Rest * (3 - 2 * s.Rest);
        for (int b = 0; b < _clip.Bones; b++)
            bones[b] = _clip.Pose("grow", "rest", ease, s.Time, b);
        s.Model.SetBoneTransformations(bones);
    }

    private static void Remove(Shown s)
    {
        if (s.Model.IsValid)
            s.Model.Dispose();
        if (s.Root.IsValid)
            s.Root.Dispose();
    }

    public static void Leave()
    {
        foreach (var s in All.Values)
            Remove(s);
        All.Clear();
        _client = null;
        _last = 0;
    }

    /// <summary>The game is about to quit: the renderer still listens now, soon it doesn't. Nothing is made after this.</summary>
    public static void Exit()
    {
        _exiting = true;
        Leave();
    }
}
