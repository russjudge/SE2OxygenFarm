using Keen.Game2.Simulation.WorldObjects.Characters;
using Keen.Game2.Simulation.WorldObjects.CubeBlocks;
using Keen.Game2.Simulation.WorldObjects.CubeBlocks.ResourceDistribution.Resources;
using Keen.Game2.Simulation.WorldObjects.CubeGrids.ResourceDistribution;
using Keen.Game2.Simulation.WorldObjects.CubeGrids.ResourceDistribution.Conveyors;
using Keen.Game2.Simulation.WorldObjects.CubeGrids.ResourceDistribution.Resources;
using Keen.VRage.Core.Game.Data;
using Keen.VRage.Core.Game.Extensions;
using Keen.VRage.Core.Game.Systems;
using Keen.VRage.DCS.Components;
using Keen.VRage.Library.Definitions;
using Keen.VRage.Library.Mathematics;
using Keen.VRage.Library.Utils;
using Keen.VRage.Multiplayer.SecureIds;
using SE2Core;

namespace SE2OxygenFarm.Game;

/// <summary>
/// Lets every farm that is built, switched on, has power and stands in the sun offer oxygen to the conveyors it is connected to, as the
/// O2/H2 generator does. The game does the rest: it fills the tanks on those conveyors with it, or hands it to a seat.
/// The 20 kW is an ordinary powered block's: the game takes it and says whether there was enough.
/// </summary>
internal static class OxygenServer
{
    private static readonly Guid Oxygen = new("d129d38e-116d-4424-a1a8-bbb298ac9dba"), SuitOxygen = new("c162f32f-75ab-4d17-8a49-696dc6caf1ff"),
        PlayersLifeSupport = new("00da143c-80aa-4695-ad28-a4ff7646bdbc");
    private const ushort Priority = 10;      // like the O2/H2 generator: before anything is taken from a tank
    private const double UsualUse = 0.05;    // litres a second, in case the game's own number can't be found
    private const int LookEvery = 15, TellEvery = 10;

    private static readonly Dictionary<object, int> Misses = new();
    private static Session? _server;
    private static ResourceTypeDefinition? _oxygen;
    private static double _playerUses = UsualUse;
    private static long _tick;
    private static SunWatch? _sun;

    /// <summary>For the client, which has its own copy of every ship: where each farm is and whether the sun shines on it.</summary>
    internal readonly record struct SunAt(Vector3D Place, BoundingBoxI Cells, bool Sunny);
    private static volatile SunAt[] _sunOn = [];
    public static SunAt[] SunOn => _sunOn;
    private static bool _said;

    public static void Leave()
    {
        if (_server == null)
            return;
        _server = null;
        _oxygen = null;
        _said = false;
        _sun = null;
        _sunOn = [];
        Misses.Clear();
        FarmBoard.Found = new Dictionary<object, FarmView>();
    }

    public static void Tick(Session server)
    {
        if (!ReferenceEquals(server, _server))
        {
            Leave();
            _server = server;
            Look();
            _sun = new SunWatch(server);
        }
        if (_oxygen == null)
            return;
        double rate = Output.Rate(_playerUses, Tuning.Current);
        int number = 0;
        bool tell = _tick % TellEvery == 0;
        List<SunAt>? told = null;
        foreach (var farm in Farms.Server)
        {
            number++;
            var block = farm.Block;
            if (!ReferenceEquals(block.Entity.Scene, server.Scene))
                continue;    // of a world that is being left
            if (block.Functional)
                _sun!.Look(farm, _tick, number);
            Offer(server, farm, block.Functional && block.Enabled && block.Supplied && farm.Sunny ? rate : 0);
            if (tell && farm.Looked >= Sunlight.Points && block.Entity.TryGet<CubeBlockComponent>() is { } cube)
                (told ??= []).Add(new SunAt(block.Entity.Data.GetWorldTransform().Position, cube.AABB, farm.Sunny));
        }
        if (tell)
            _sunOn = told?.ToArray() ?? [];
        if (_tick++ % LookEvery == 0)
            Answer(server, rate);
    }

    /// <summary>What a player breathes is the game's own number, so that 40% stays 40% if a game update changes it.</summary>
    private static void Look()
    {
        var all = Singleton<DefinitionManager>.Instance;
        _oxygen = null;
        if (!all.TryGetDefinition<ResourceTypeDefinition>(Oxygen, out var oxygen))
            Log.Write("The game's oxygen is gone; the farms make nothing.");
        else
            _oxygen = oxygen;
        _playerUses = UsualUse;
        if (all.TryGetDefinition<CharacterLifeSupportComponentDefinition>(PlayersLifeSupport, out var life))
            foreach (var s in life.LifeSupportStats)
                if (s.Stat?.Guid == SuitOxygen && s.Consumption > 0)
                    _playerUses = s.Consumption;
        Log.Write($"A player breathes {_playerUses:0.####} L/s; a farm makes {Output.Rate(_playerUses, Tuning.Current):0.####} L/s.");
    }

    private static void Offer(Session server, ServerFarm farm, double litres)
    {
        if (farm.Offers == litres)
            return;
        farm.Offers = litres;
        if (litres > 0)
        {
            var node = ResourceNode.CreateProducer(_oxygen!.Name, (FixedPoint)litres, Priority);
            if (farm.HasSource)
                farm.Source.Set(node);
            else
                // Attached to the entity, not to the block's component: the component would take this flow for its electricity.
                farm.Source = node.AttachTo(farm.Block.Entity);
            (farm.HasSource, farm.Home) = (true, server);
        }
        else if (farm.HasSource)
            farm.Source.TryRemove<ResourceNode>();
        if (!_said && litres > 0)
        {
            _said = true;
            Log.Write($"First farm at work: {litres:0.####} L/s.");
        }
    }

    // ------------------------------------------------------------------ the terminal's questions
    private static void Answer(Session server, double rate)
    {
        var selected = FarmBoard.Selected;
        if (selected.Count == 0)
        {
            Misses.Clear();
            if (FarmBoard.Found.Count > 0)
                FarmBoard.Found = new Dictionary<object, FarmView>();
            return;
        }
        var found = new Dictionary<object, FarmView>();
        foreach (var key in selected)
        {
            // asking about a removed block writes a line in the game's log each time
            if (key is not EntityId id || Misses.GetValueOrDefault(key) > 5)
                continue;
            var entity = server.SessionComponents.Components.OfType<ISecureEntityIds>().FirstOrDefault()?.TryGetEntity(id, null);
            if (entity?.TryGet<PowerableBlockComponent>() is { } block && Farms.Find(block) is { } farm)
                found[key] = See(server, farm, rate);
            else
                Misses[key] = Misses.GetValueOrDefault(key) + 1;
        }
        FarmBoard.Found = found;
    }

    private static FarmView See(Session server, ServerFarm farm, double rate)
    {
        var block = farm.Block;
        double making = farm.HasSource && farm.Source.TryGet<ResourceFlow>(out var flow) ? -(double)flow.CurrentFlow : 0;
        int tanks = 0;
        double litres = 0, room = 0;
        var conveyors = block.Grid?.Entity.TryGet<ConveyorSystemComponent>();
        if (conveyors?.TryGetGroup(block.Entity.DEntity) is { } ours)
        {
            // Everything the game fills from here: the farm's own conveyors and those joined to them on other grids.
            var reached = new Dictionary<ConveyorSystemComponent, HashSet<ConveyorGroup>> { [conveyors] = [ours] };
            foreach (var other in conveyors.ConveyorGroupConnections.IterateConnectedGroups(ours))
                if (reached.TryGetValue(other.System, out var groups))
                    groups.Add(other.Group);
                else
                    reached[other.System] = [other.Group];
            foreach (var e in server.GetEntitiesOfType<ResourceContainerComponent>())
                if (e.TryGet<ResourceContainerComponent>() is { } tank && tank.ResourceType?.Guid == Oxygen
                    && e.TryGet<CubeBlockComponent>()?.Grid?.Entity.TryGet<ConveyorSystemComponent>() is { } its
                    && reached.TryGetValue(its, out var joined) && its.TryGetGroup(e.DEntity) is { } group && joined.Contains(group))
                {
                    tanks++;
                    litres += (double)tank.CurrentChargeValue;
                    room += (double)tank.MaxChargeValue;
                }
        }
        return Output.Describe(block.Functional, block.Enabled, block.Supplied, farm.Sunny || farm.Looked < Sunlight.Points, rate, making, _playerUses, tanks, litres, room);
    }
}
