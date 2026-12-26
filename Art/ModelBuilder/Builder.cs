using System.Collections.Immutable;
using Keen.VRage.ContentPipeline.Project.Features.AssetProcessing;
using Keen.VRage.ContentPipeline.Models;
using Keen.VRage.ContentPipeline.ModelsBase;
using Keen.VRage.Core.EngineComponents.Utils;
using Keen.VRage.Core.Model;
using Keen.VRage.Library.Mathematics;
using Keen.VRage.Library.Memory;
using Keen.VRage.Library.Reflection;
using Keen.VRage.Library.Utils;
using Keen.VRage.Physics;
using Keen.VRage.Physics.Colliders;
using Keen.VRage.Physics.Havok;

static class Builder
{
    const string Block = "OxygenFarm750", Water = "e7a35c18-4d92-4f60-8b1e-52c96d0f0020";
    // the game's own block materials, by the names used in Blender, and our water
    static readonly Dictionary<string, string> Whole = new()
    {
        ["PaintedMetalColorable"] = "be89c5c3-25ce-42e9-93f9-72ba32c3d8a7", ["PaintedMetalDarker"] = "cb933a73-bce4-4224-a7d8-c5083935dac8", ["BrushedMetal"] = "0c3be477-8bff-4e2c-8a0e-d7d842905ae9",
        ["ClearGlass"] = "30072ea8-c740-4a4c-8c5c-1276d102d939", ["FarmWater"] = Water,
    };
    static readonly Dictionary<string, string> Broken = new()
    {
        ["PaintedMetalColorable"] = "d8847d2a-cbb3-4982-9036-ee7785cce3c1", ["PaintedMetalDarker"] = "ea15e749-58ce-4ca8-95e2-307af0bd273d", ["BrushedMetal"] = "d2d76bf2-2c7c-4798-8eec-c515c07b84cc",
        ["ClearGlass"] = "8badb36c-3551-4f48-b1c1-b86c34bed900", /* cracked window glass */ ["FarmWater"] = Water,
    };

    // In metres, on the 0.25 m cells. The box over the bottom cube, and the one round the tube.
    static readonly (Vector3 Min, Vector3 Max) Base = (new(-1.125f), new(1.375f)), Tube = (new(-1.125f, 1.375f, -1.125f), new(1.375f, 6.375f, 1.375f));

    public static int Run(string fbx, string output)
    {
        var physics = VRageHavok.Create((s, m) => { if (s >= Keen.VRage.Library.Diagnostics.LogSeverity.Warning) Console.WriteLine($"  physics {s}: {m}"); });
        // the engine part keeps its services in its own execution context; work inside that one
        var inner = ((Keen.VRage.DCS.Components.Component)physics).Entity.Get<SelfContainedEngineComponent>();
        ExecutionContext.Restore((ExecutionContext)typeof(SelfContainedEngineComponent).GetField("_context", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance).GetValue(inner));
        if (!BumpAllocator.Instance.Initialized) BumpAllocator.Instance.Initialize();
        var loader = new ModelProcessorLoader(physics);
        Directory.CreateDirectory(output);
        IPhysicsCollider Box((Vector3 Min, Vector3 Max) b)
        {
            var args = new BoxColliderArgs(new OrientedBoundingBox((b.Min + b.Max) * 0.5f, (b.Max - b.Min) * 0.5f, Quaternion.Identity));
            args.ConvexParameters.BuildMassProperties = true;
            IPhysicsCollider one = physics.Colliders.AllocateBox(args);
            physics.Colliders.SetScaledMassProperties(one);
            return one;
        }
        // What the ship bumps into: the cube, and an eight-sided column where the tube is, so that you can walk up to the glass.
        IPhysicsCollider Column()
        {
            var args = new CylinderColliderArgs(new Vector3(0.125f, 1.375f, 0.125f), new Vector3(0.125f, 6.375f, 0.125f), 1.2f, 16);
            args.ConvexParameters.BuildMassProperties = true;
            IPhysicsCollider one = physics.Colliders.AllocateCollider(args);
            physics.Colliders.SetScaledMassProperties(one);
            return one;
        }
        byte[] Bytes(params IPhysicsCollider[] parts)
        {
            var whole = parts[0];
            if (parts.Length > 1)
            {
                var instances = new Buffer<ICompoundCollider.CompoundInstance>(parts.Length, Allocator.Heap, "farm");
                foreach (var p in parts) instances.Add(new ICompoundCollider.CompoundInstance(p));
                whole = physics.Colliders.AllocateCollider(new StaticCompoundColliderArgs(instances));
            }
            physics.Colliders.SetScaledMassProperties(whole);   // the game refuses a block model without them
            if (!whole.TryGetMassProperties(out var mass)) throw new Exception("the collider has no mass properties");
            Console.WriteLine($"  collider: volume {mass.Volume}");
            using Buffer<byte> bytes = default;
            physics.Colliders.SerializeColliders(new ReadOnlySpan<IPhysicsCollider>(in whole), bytes);
            return bytes.Data.ToArray();
        }
        // solid: collisions. cells: the whole 1 x 1 x 3 is taken, so nothing can be built into the corners beside the tube.
        // mounts: only the bottom cube, so neighbours can attach there and nowhere on the tube.
        byte[] solid = Bytes(Box(Base), Column()), cells = Bytes(Box(Base), Box(Tube)), mounts = Bytes(Box(Base));
        int bad = 0;
        foreach (var (kind, name, materials) in new[] { ("NonFractured", Block, Whole), ("Fractured", Block + "_Fractured", Whole), ("Deformed", Block + "_Deformed", Broken) })
        {
            var lods = new List<ModelData>();
            for (int i = 0; File.Exists(Path.Combine(fbx, kind, name + (i > 0 ? $"_LOD{i}" : "") + ".fbx")); i++)
            {
                var problems = new List<ProcessingProblem>();
                if (!loader.LoadModel(Path.Combine(fbx, kind, name + (i > 0 ? $"_LOD{i}" : "") + ".fbx")).IsSuccess(problems, out ModelData m)) { Report(name, problems); return 1; }
                Report(name, problems);
                lods.Add(m);
            }
            var settings = new ModelAssetData { MaterialAssignments = new(), MaterialStateOverrides = new(), GeometryAssets = new() };
            var shapes = settings.CollisionShapesAsset; shapes.GeneratePreciseCollider = true; settings.CollisionShapesAsset = shapes;
            var found = new List<ProcessingProblem>();
            if (!ModelAssetProcessorUtils.ProcessModelData(lods.ToArray(), new ModelPhysicsData(physics, solid, cells, mounts, 0, ImmutableArray<PhysicsColliderData>.Empty), settings).IsSuccess(found, out ProcessedModelData data)) { Report(name, found); return 1; }
            Report(name, found);
            var used = data.LODs.SelectMany(l => l.Mesh.Parts).Select(p => p.Material.ToString()).Distinct().ToList();
            foreach (var u in used.Where(u => !materials.ContainsKey(u))) { Console.WriteLine($"  {name}: unknown material '{u}'"); bad++; }
            var model = data.Model;
            model.MaterialAssignments = used.Where(materials.ContainsKey).ToDictionary(u => new MeshMaterialId(u), u => Guid.Parse(materials[u]));
            data = data with { Model = model };
            if (!ModelAssetProcessorUtils.Serialize(output, name + ".model", data).IsSuccess(found, out _)) { Report(name, found); return 1; }
            Console.WriteLine($"{name}.vrm: {new FileInfo(Path.Combine(output, name + ".vrm")).Length:n0} bytes, {lods.Count} levels of detail, box {model.BoundingBox.Min} to {model.BoundingBox.Max}, parts {string.Join(", ", data.LODs[0].Mesh.Parts.Select(p => p.PartId))}".Insert(0, $"{string.Join(" / ", data.LODs.Select(l => "sections " + string.Join(", ", l.Mesh.Sections.Select(x => x.Name))))}; "));
        }
        return bad;
    }

    static void Report(string name, List<ProcessingProblem> problems) { foreach (var p in problems) Console.WriteLine($"  {name}: {p}"); problems.Clear(); }
}
