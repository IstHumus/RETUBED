using System;

namespace PortTest
{
    // Mirrors porttest_index.json written by tools/build_test_content.py.
    [Serializable] public class PortTestEntry { public string name; public long offset; public long size; }
    [Serializable] public class PortTestScene { public string bundle; public string[] dependencies; }
    [Serializable]
    public class PortTestIndex
    {
        public string container;
        public string module;
        public string primary;
        public PortTestEntry[] bundles;
        public PortTestEntry[] banks;
        public PortTestScene[] scenes;

        public PortTestEntry Find(string bundleName)
        {
            foreach (var b in bundles) if (b.name == bundleName) return b;
            return null;
        }
    }
}
