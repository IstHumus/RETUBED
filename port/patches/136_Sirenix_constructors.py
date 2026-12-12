"""Sirenix.Serialization: constructors whose base call Rewind left as `base..ctor(...)` / a note (see port/REPAIRS.md #136).
RUNTIME. After 135.

The field assignments Rewind put before the base call are the fields' initializers (they run before the base
constructor in C# too), so they move back to the declarations and the base call becomes `: base(...)`:
* BinaryDataReader() / (Stream, DeserializationContext) (0x8BE6144 / 0x8BE6224): buffer = new byte[0x19000],
  types = new Dictionary<int, Type>(16); BaseDataReader(null, null) inlined in the parameterless one
  (BaseDataReaderWriter ctor, context = null, no stream); then internalBufferBackup = buffer.
* BinaryDataWriter() / (Stream, SerializationContext) (0x8BEBAD8 / 0x8BEBBF4): small_buffer = new byte[16],
  buffer = new byte[0x19000], types = new Dictionary<Type, int>(16, FastTypeComparer.Instance); base(null, null) /
  base(stream, context).
* WeakGenericCollectionFormatter(Type, Type) (0x8C0992C): : base(collectionType).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, SRC

TAG = '// REPAIRED (port/REPAIRS.md #136)'
if not os.path.isdir(os.path.join(SRC, 'Sirenix.Serialization')):
    print('136: no Sirenix in the tree'); sys.exit(0)
D = os.path.join('Sirenix.Serialization', 'Sirenix', 'Serialization')


def sub(s, old, new, what):
    if s.count(old) != 1: raise SystemExit(f'136: {what} x{s.count(old)}')
    return s.replace(old, new)


P = os.path.join(D, 'BinaryDataReader.cs'); s = read(P)
s = sub(s, '		private byte[] buffer;\n', '		private byte[] buffer = new byte[102400];\n', 'reader buffer field')
s = sub(s, '		private Dictionary<int, Type> types;\n', '		private Dictionary<int, Type> types = new Dictionary<int, Type>(16);\n', 'reader types field')
s = sub(s, '''		public BinaryDataReader()
		{
			__Rewind.Note("1 part(s) of this method were not recovered: base constructor call not recovered (BaseDataReader)");
			buffer = new byte[102400];
			__Rewind.Note("base constructor call not recovered (BaseDataReader)");
			types = new Dictionary<int, Type>(16);
			Context = null;
			internalBufferBackup = buffer;
		}''', f'''		public BinaryDataReader() : base(null, null) {TAG}
		{{
			internalBufferBackup = buffer;
		}}''', 'reader ctor()')
s = sub(s, '''		public BinaryDataReader(Stream stream, DeserializationContext context)
		{
			buffer = new byte[102400];
			types = new Dictionary<int, Type>(16);
			base..ctor(stream, context);
			internalBufferBackup = buffer;
		}''', f'''		public BinaryDataReader(Stream stream, DeserializationContext context) : base(stream, context) {TAG}
		{{
			internalBufferBackup = buffer;
		}}''', 'reader ctor(stream, context)')
write(P, s)

P = os.path.join(D, 'BinaryDataWriter.cs'); s = read(P)
s = sub(s, '		private readonly byte[] small_buffer;\n', '		private readonly byte[] small_buffer = new byte[16];\n', 'writer small_buffer field')
s = sub(s, '		private readonly byte[] buffer;\n', '		private readonly byte[] buffer = new byte[102400];\n', 'writer buffer field')
s = sub(s, '		private readonly Dictionary<Type, int> types;\n',
        '		private readonly Dictionary<Type, int> types = new Dictionary<Type, int>(16, FastTypeComparer.Instance);\n', 'writer types field')
s = sub(s, '''		public BinaryDataWriter()
		{
			__Rewind.Note("1 part(s) of this method were not recovered: base constructor call not recovered (BaseDataWriter)");
			small_buffer = new byte[16];
			buffer = new byte[102400];
			__Rewind.Note("base constructor call not recovered (BaseDataWriter)");
			types = new Dictionary<Type, int>(16, FastTypeComparer.Instance);
			Context = null;
		}''', f'''		public BinaryDataWriter() : base(null, null) {TAG}
		{{
		}}''', 'writer ctor()')
s = sub(s, '''		public BinaryDataWriter(Stream stream, SerializationContext context)
		{
			small_buffer = new byte[16];
			buffer = new byte[102400];
			types = new Dictionary<Type, int>(16, FastTypeComparer.Instance);
			base..ctor(stream, context);
		}''', f'''		public BinaryDataWriter(Stream stream, SerializationContext context) : base(stream, context) {TAG}
		{{
		}}''', 'writer ctor(stream, context)')
write(P, s)

P = os.path.join(D, 'WeakGenericCollectionFormatter.cs'); s = read(P)
s = sub(s, '''		public WeakGenericCollectionFormatter(Type collectionType, Type elementType)
		{
			Type elementType2 = null;
			base..ctor(collectionType);''', f'''		public WeakGenericCollectionFormatter(Type collectionType, Type elementType) : base(collectionType) {TAG}
		{{
			Type elementType2 = null;''', 'WeakGenericCollectionFormatter ctor')
write(P, s)
print('136: Sirenix constructors (BinaryDataReader x2, BinaryDataWriter x2, WeakGenericCollectionFormatter)')
