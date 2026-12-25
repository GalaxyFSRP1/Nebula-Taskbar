// Puts the changed YASB parts from files\patch into YASB's library.zip, and can tell whether they are in already.
// The new parts are added at the end of the file and a new table of contents is written after them. Nothing is recompressed.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

namespace NebulaTaskbar
{
    public static class LibraryPatch
    {
        const string Marker = "core/utils/icons/nebula.pyc";   // only exists in a patched library

        class Entry { public string Name; public byte[] Record; public uint Offset; public uint Size; public int Method; }

        class Library
        {
            public byte[] Data; public uint TableStart; public List<Entry> Entries = new List<Entry>();

            public Library(string path)
            {
                Data = File.ReadAllBytes(path);
                int end = Data.Length - 22;
                while (end >= 0 && BitConverter.ToUInt32(Data, end) != 0x06054b50) end--;
                if (end < 0) throw new InvalidDataException("YASB's library file has an unknown format.");
                int count = BitConverter.ToUInt16(Data, end + 10);
                TableStart = BitConverter.ToUInt32(Data, end + 16);
                if (count == 0xffff || TableStart == 0xffffffff) throw new InvalidDataException("YASB's library file is too large to change.");
                int at = (int)TableStart;
                for (int i = 0; i < count; i++)
                {
                    if (BitConverter.ToUInt32(Data, at) != 0x02014b50) throw new InvalidDataException("YASB's library file is damaged.");
                    int name = BitConverter.ToUInt16(Data, at + 28);
                    int size = 46 + name + BitConverter.ToUInt16(Data, at + 30) + BitConverter.ToUInt16(Data, at + 32);
                    Entry e = new Entry();
                    e.Name = Encoding.UTF8.GetString(Data, at + 46, name);
                    e.Record = new byte[size];
                    Array.Copy(Data, at, e.Record, 0, size);
                    e.Method = BitConverter.ToUInt16(Data, at + 10);
                    e.Size = BitConverter.ToUInt32(Data, at + 24);
                    e.Offset = BitConverter.ToUInt32(Data, at + 42);
                    Entries.Add(e);
                    at += size;
                }
            }

            public Entry Find(string name) { return Entries.Find(delegate (Entry e) { return e.Name == name; }); }

            public byte[] Read(Entry e)
            {
                if (e.Method != 0) throw new InvalidDataException("YASB's library file is packed in an unexpected way.");
                int at = (int)e.Offset;
                at += 30 + BitConverter.ToUInt16(Data, at + 26) + BitConverter.ToUInt16(Data, at + 28);
                byte[] b = new byte[e.Size];
                Array.Copy(Data, at, b, 0, b.Length);
                return b;
            }
        }

        static SortedDictionary<string, byte[]> Parts(string folder)
        {
            SortedDictionary<string, byte[]> parts = new SortedDictionary<string, byte[]>(StringComparer.Ordinal);
            foreach (string f in Directory.GetFiles(folder, "*.pyc"))
                parts[Path.GetFileNameWithoutExtension(f).Replace('.', '/') + ".pyc"] = File.ReadAllBytes(f);
            // Plain Python files are for parts that are new or changed since YASB's own copy was built. Python runs
            // them straight from the library, so they need no matching bytecode. The old .pyc of the same name goes.
            foreach (string f in Directory.GetFiles(folder, "*.py"))
                parts[Path.GetFileNameWithoutExtension(f).Replace('.', '/') + ".py"] = File.ReadAllBytes(f);
            if (!parts.ContainsKey(Marker)) throw new FileNotFoundException("Some files of this taskbar are missing. Extract the zip again.");
            return parts;
        }

        static bool Same(byte[] a, byte[] b)
        {
            if (a.Length != b.Length) return false;
            for (int i = 0; i < a.Length; i++) if (a[i] != b[i]) return false;
            return true;
        }

        public static bool IsPatched(string library) { return new Library(library).Find(Marker) != null; }

        public static bool IsCurrent(string library, string folder)
        {
            Library lib = new Library(library);
            foreach (KeyValuePair<string, byte[]> p in Parts(folder))
            {
                Entry e = lib.Find(p.Key);
                if (e == null || !Same(lib.Read(e), p.Value)) return false;
                // A source file is only current when the old bytecode next to it is gone
                if (p.Key.EndsWith(".py") && lib.Find(p.Key + "c") != null) return false;
            }
            return true;
        }

        public static void Apply(string original, string folder, string output)
        {
            Library lib = new Library(original);
            SortedDictionary<string, byte[]> parts = Parts(folder);
            foreach (KeyValuePair<string, byte[]> p in parts)
            {
                if (p.Key.Contains("nebula")) continue;   // our own parts, YASB has nothing by that name
                Entry e = lib.Find(p.Key);
                if (e == null) throw new InvalidDataException("This YASB is built differently.");
                byte[] old = lib.Read(e);
                // The first four bytes say which Python the part is made for
                for (int i = 0; i < 4; i++) if (old[i] != p.Value[i]) throw new InvalidDataException("This YASB uses another version of Python.");
            }
            using (MemoryStream s = new MemoryStream())
            using (BinaryWriter w = new BinaryWriter(s))
            {
                w.Write(lib.Data, 0, (int)lib.TableStart);
                List<byte[]> table = new List<byte[]>();
                HashSet<string> replaced = new HashSet<string>(parts.Keys);
                foreach (string key in parts.Keys) if (key.EndsWith(".py")) replaced.Add(key + "c");
                foreach (Entry e in lib.Entries) if (!replaced.Contains(e.Name)) table.Add(e.Record);
                foreach (KeyValuePair<string, byte[]> p in parts)
                {
                    byte[] name = Encoding.UTF8.GetBytes(p.Key);
                    uint offset = (uint)s.Position;
                    byte[] fields = Fields(name, p.Value);
                    w.Write(0x04034b50u); w.Write(fields); w.Write(name); w.Write(p.Value);
                    using (MemoryStream r = new MemoryStream())
                    using (BinaryWriter c = new BinaryWriter(r))
                    {
                        c.Write(0x02014b50u); c.Write((ushort)20); c.Write(fields);
                        c.Write((ushort)0); c.Write((ushort)0); c.Write((ushort)0); c.Write(0u); c.Write(offset); c.Write(name);
                        c.Flush(); table.Add(r.ToArray());
                    }
                }
                uint start = (uint)s.Position;
                foreach (byte[] r in table) w.Write(r);
                uint length = (uint)s.Position - start;
                w.Write(0x06054b50u); w.Write((ushort)0); w.Write((ushort)0); w.Write((ushort)table.Count); w.Write((ushort)table.Count);
                w.Write(length); w.Write(start); w.Write((ushort)0);
                w.Flush();
                File.WriteAllBytes(output, s.ToArray());
            }
            if (!IsCurrent(output, folder)) throw new InvalidDataException("The changed library file did not pass the check.");
        }

        static byte[] Fields(byte[] name, byte[] data)
        {
            using (MemoryStream s = new MemoryStream())
            using (BinaryWriter w = new BinaryWriter(s))
            {
                w.Write((ushort)20); w.Write((ushort)0); w.Write((ushort)0);        // version, flags, stored
                w.Write((ushort)0); w.Write((ushort)0x5C21);                          // 2026-01-01 00:00
                w.Write(Crc(data)); w.Write((uint)data.Length); w.Write((uint)data.Length);
                w.Write((ushort)name.Length); w.Write((ushort)0);
                w.Flush();
                return s.ToArray();
            }
        }

        static uint Crc(byte[] data)
        {
            uint crc = 0xffffffff;
            foreach (byte b in data)
            {
                crc ^= b;
                for (int i = 0; i < 8; i++) crc = (crc & 1) != 0 ? (crc >> 1) ^ 0xEDB88320u : crc >> 1;
            }
            return ~crc;
        }
    }
}
