using System.Text;
using Keen.VRage.Library.Mathematics;

namespace SE2OxygenFarm;

/// <summary>The kelp's movements, as written by Art\game_files.py: every bone's place, turn and size in the model's space, frame by frame.</summary>
public sealed class KelpClip
{
    private const int Numbers = 8;   // x y z, quaternion x y z w, size

    private readonly Dictionary<string, (int Frames, float[] Data)> _clips = new();
    private float _fps;
    public int Bones { get; private set; }

    public static KelpClip Read(string file)
    {
        using var f = new BinaryReader(File.OpenRead(file));
        int bones = f.ReadInt32(), clips = f.ReadInt32();
        if (bones is < 1 or > 255 || clips is < 1 or > 20)
            throw new InvalidDataException($"{Path.GetFileName(file)} is not an animation file.");
        var k = new KelpClip { Bones = bones, _fps = f.ReadSingle() };
        for (int c = 0; c < clips; c++)
        {
            var name = Encoding.UTF8.GetString(f.ReadBytes(f.ReadInt32()));
            int frames = f.ReadInt32();
            var data = new float[frames * bones * Numbers];
            var bytes = f.ReadBytes(data.Length * 4);
            if (frames < 2 || bytes.Length != data.Length * 4)
                throw new InvalidDataException($"{Path.GetFileName(file)} is cut short.");
            Buffer.BlockCopy(bytes, 0, data, 0, bytes.Length);
            k._clips[name] = (frames, data);
        }
        return k;
    }

    /// <summary>One bone at a time in seconds (the clip repeats), `mix` of the way from clip a to clip b.</summary>
    public Matrix Pose(string a, string b, float mix, double seconds, int bone)
    {
        Sample(a, seconds, bone, out var at, out var turn, out float size);
        if (mix > 0)
        {
            Sample(b, seconds, bone, out var at2, out var turn2, out float size2);
            at += (at2 - at) * mix;
            turn = Mix(turn, turn2, mix);
            size += (size2 - size) * mix;
        }
        var m = Matrix.CreateScale(new Vector3(Math.Max(size, .001f))) * Matrix.CreateFromQuaternion(turn);
        m.Translation = at;
        return m;
    }

    private void Sample(string clip, double seconds, int bone, out Vector3 at, out Quaternion turn, out float size)
    {
        var (frames, d) = _clips[clip];
        int last = frames - 1;       // the same picture as the first
        double t = seconds * _fps % last;
        if (t < 0)
            t += last;
        int f = Math.Min((int)t, last - 1), i = (f * Bones + bone) * Numbers, j = i + Bones * Numbers;
        float k = (float)(t - f);
        at = new Vector3(d[i] + (d[j] - d[i]) * k, d[i + 1] + (d[j + 1] - d[i + 1]) * k, d[i + 2] + (d[j + 2] - d[i + 2]) * k);
        turn = Mix(new Quaternion(d[i + 3], d[i + 4], d[i + 5], d[i + 6]), new Quaternion(d[j + 3], d[j + 4], d[j + 5], d[j + 6]), k);
        size = d[i + 7] + (d[j + 7] - d[i + 7]) * k;
    }

    private static Quaternion Mix(Quaternion a, Quaternion b, float k)
    {
        float s = a.X * b.X + a.Y * b.Y + a.Z * b.Z + a.W * b.W < 0 ? -k : k, r = 1 - k;
        float x = a.X * r + b.X * s, y = a.Y * r + b.Y * s, z = a.Z * r + b.Z * s, w = a.W * r + b.W * s, l = MathF.Sqrt(x * x + y * y + z * z + w * w);
        return l < 1e-6f ? a : new Quaternion(x / l, y / l, z / l, w / l);
    }
}
