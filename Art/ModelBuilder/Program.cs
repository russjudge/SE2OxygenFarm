// ModelBuilder <Game2 folder> block <fbx folder> <output folder>
// ModelBuilder <Game2 folder> life <file.mesh> <output .vrm> <material GUID>
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Runtime.Loader;

// lets the engine's physics run on its own, outside the game
if (args[1] == "block") AppContext.SetData("Keen.VRage.Library.UsePerExecutionContextSingletons", true);
AppContext.SetData("Keen.VRage.Library.DefaultMetadataContextAssemblies", "VRage.Core;VRage.Core.Game;VRage.Physics");
var game = args[0];
AssemblyLoadContext.Default.Resolving += (c, n) => { var p = Path.Combine(game, n.Name + ".dll"); return File.Exists(p) ? c.LoadFromAssemblyPath(p) : null; };
AssemblyLoadContext.Default.ResolvingUnmanagedDll += (a, n) => { foreach (var f in new[] { n, n + ".dll", n.Replace(".dll", "") + "64.dll" }) if (NativeLibrary.TryLoad(Path.Combine(game, f), out var h)) return h; return 0; };
Environment.SetEnvironmentVariable("PATH", game + ";" + Environment.GetEnvironmentVariable("PATH"));
return args[1] == "life" ? Life(args) : Block(args);

// Apart, so that nothing of the game is looked up before its folder is known.
[MethodImpl(MethodImplOptions.NoInlining)] static int Life(string[] a) => Skinned.Build(a[2], a[3], Guid.Parse(a[4]));
[MethodImpl(MethodImplOptions.NoInlining)] static int Block(string[] a) => Builder.Run(a[2], a[3]);
