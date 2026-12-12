"""The game's I2 Localization table (Resources "I2Languages", an I2.Loc.LanguageSourceAsset) as <content dir>/i2languages.json.

The Quest player keeps it in data.unity3d/resources.assets (Resources name "i2languages", path id 1667): a MonoBehaviour
(ScriptableObject) whose script is in globalgamemanagers.assets, so build_resources_bundle.py leaves it out of
builtin_resources.unity3d (it is in builtin_resources.json "skipped"). Without it every LocalizationManager lookup on PC
returns the term itself ("UIstrings/...", "ChallengeDefs/...") - see port/REPAIRS.md #420 / #421.

resources.assets has no type trees; the object is read with the serialized layout of the game's classes (metadata
order, _analysis/v200584/rewind_dump/dump.cs; [NonSerialized] fields skipped as I2 2.8.22 marks them in a player build):

  MonoBehaviour: m_GameObject PPtr, m_Enabled bool, m_Script PPtr, m_Name string
  LanguageSourceAsset.mSource (LanguageSourceData):
    bool UserAgreesToHaveItOnTheScene, bool UserAgreesToHaveItInsideThePluginsFolder, bool GoogleLiveSyncIsUptoDate,
    List<TermData> mTerms {string Term; int TermType; string[] Languages; byte[] Flags; string[] Languages_Touch},
    bool CaseInsensitiveTerms, int OnMissingTranslation, string mTerm_AppName,
    List<LanguageData> mLanguages {string Name; string Code; byte Flags},
    bool IgnoreDeviceLanguage, int _AllowUnloadingLanguages, string Google_WebServiceURL, string Google_SpreadsheetKey,
    string Google_SpreadsheetName, string Google_LastUpdatedVersion, int GoogleUpdateFrequency,
    int GoogleInEditorCheckFrequency, int GoogleUpdateSynchronization, float GoogleUpdateDelay, List<Object> Assets
  (Unity script serialization: every bool / byte is followed by 4-byte alignment, strings and byte arrays too.)
The reader must consume the object exactly; any other size stops the tool.

Output: JSON in the form UnityEngine.JsonUtility reads into a LanguageSourceAsset (FromJsonOverwrite) - field names are
the C# field names; Assets is left out (the shipped table has none: checked). The PC player loads it at start-up
(Footlong.PortCompat.PortI2Languages, REPAIRS #421) and registers it with I2's ResourceManager under the name
"I2Languages", where LocalizationManager.RegisterSourceInResources finds it exactly as Resources.Load finds it on Quest.

  python build_i2_languages.py --out port/unity_test_kit_out_full [--apk v200584/com.rustltd.h3vr2.apk] [--sample N]
"""
import os, sys, io, json, struct, zipfile, argparse, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE   # the repo root: the first parent with port/gamever.py (kit tools/ or a work folder)
while not os.path.exists(os.path.join(ROOT, 'port', 'gamever.py')) and os.path.dirname(ROOT) != ROOT:
    ROOT = os.path.dirname(ROOT)
if os.path.join(ROOT, 'port') not in sys.path: sys.path.append(os.path.join(ROOT, 'port'))
import UnityPy
UnityPy.config.FALLBACK_UNITY_VERSION = '6000.3.3f1'

RESOURCE_NAME = 'i2languages'
OUT_FILE = 'i2languages.json'


class Reader:
    def __init__(self, b):
        self.b, self.o = b, 0

    def align(self):
        self.o = (self.o + 3) & ~3

    def i32(self):
        v = struct.unpack_from('<i', self.b, self.o)[0]; self.o += 4; return v

    def f32(self):
        v = struct.unpack_from('<f', self.b, self.o)[0]; self.o += 4; return v

    def boolean(self):
        v = self.b[self.o]
        if v not in (0, 1): raise SystemExit(f'bool at {self.o:#x} is {v}: layout mismatch')
        self.o += 1; self.align(); return bool(v)

    def u8(self):
        v = self.b[self.o]; self.o += 1; self.align(); return v

    def count(self, limit=1 << 20):
        n = self.i32()
        if not 0 <= n <= limit: raise SystemExit(f'array length {n} at {self.o - 4:#x}: layout mismatch')
        return n

    def string(self):
        n = self.count(len(self.b))
        raw = self.b[self.o:self.o + n]
        if len(raw) != n: raise SystemExit(f'string past the end at {self.o:#x}')
        self.o += n; self.align()
        return raw.decode('utf-8')

    def strings(self):
        return [self.string() for _ in range(self.count())]

    def bytes_(self):
        n = self.count(len(self.b))
        v = list(self.b[self.o:self.o + n]); self.o += n; self.align(); return v

    def pptr(self):
        fid = self.i32(); pid = struct.unpack_from('<q', self.b, self.o)[0]; self.o += 8
        return fid, pid


def parse(raw):
    r = Reader(raw)
    r.pptr(); r.boolean(); r.pptr()
    name = r.string()
    if name != 'I2Languages': raise SystemExit(f'm_Name is {name!r}, expected I2Languages')
    s = {}
    s['UserAgreesToHaveItOnTheScene'] = r.boolean()
    s['UserAgreesToHaveItInsideThePluginsFolder'] = r.boolean()
    s['GoogleLiveSyncIsUptoDate'] = r.boolean()
    terms = []
    for _ in range(r.count()):
        t = {'Term': r.string(), 'TermType': r.i32()}
        t['Languages'] = r.strings()
        t['Flags'] = r.bytes_()
        t['Languages_Touch'] = r.strings()
        terms.append(t)
    s['mTerms'] = terms
    s['CaseInsensitiveTerms'] = r.boolean()
    s['OnMissingTranslation'] = r.i32()
    s['mTerm_AppName'] = r.string()
    s['mLanguages'] = [{'Name': r.string(), 'Code': r.string(), 'Flags': r.u8()} for _ in range(r.count())]
    s['IgnoreDeviceLanguage'] = r.boolean()
    s['_AllowUnloadingLanguages'] = r.i32()
    for k in ('Google_WebServiceURL', 'Google_SpreadsheetKey', 'Google_SpreadsheetName', 'Google_LastUpdatedVersion'):
        s[k] = r.string()
    s['GoogleUpdateFrequency'] = r.i32()
    s['GoogleInEditorCheckFrequency'] = r.i32()
    s['GoogleUpdateSynchronization'] = r.i32()
    s['GoogleUpdateDelay'] = r.f32()
    assets = [r.pptr() for _ in range(r.count())]
    if r.o != len(raw):
        raise SystemExit(f'read {r.o} of {len(raw)} bytes: the layout does not match the object')
    if assets: raise SystemExit(f'the table references {len(assets)} assets: not supported by the JSON form')
    nl = len(s['mLanguages'])
    for t in terms:
        if len(t['Languages']) != nl or len(t['Flags']) != nl:
            raise SystemExit(f"term {t['Term']!r}: {len(t['Languages'])} translations / {len(t['Flags'])} flags for {nl} languages")
    return s


def load_raw(apk):
    z = zipfile.ZipFile(apk)
    env = UnityPy.load(io.BytesIO(z.read('assets/bin/Data/data.unity3d')))
    bundle = list(env.files.values())[0]
    sf = bundle.files['resources.assets']
    gg = bundle.files['globalgamemanagers']
    gext = [None] + [e.path for e in gg.externals]
    rm = next(o for o in gg.objects.values() if o.type.name == 'ResourceManager').read_typetree()
    hits = [p for n, p in rm['m_Container'] if n == RESOURCE_NAME and gext[p['m_FileID']] == 'resources.assets']
    if len(hits) != 1: raise SystemExit(f'{len(hits)} Resources entries named {RESOURCE_NAME}')
    o = sf.objects[hits[0]['m_PathID']]
    if o.type.name != 'MonoBehaviour': raise SystemExit(f'{RESOURCE_NAME} is a {o.type.name}')
    return o.get_raw_data()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True, help='content folder (next to the .hdog files)')
    ap.add_argument('--apk', default=None)
    ap.add_argument('--sample', type=int, default=0, help='print N English sample terms')
    a = ap.parse_args()
    if a.apk is None:
        import gamever
        a.apk = gamever.APK
    raw = load_raw(a.apk)
    s = parse(raw)
    doc = {'mSource': s}
    data = json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    dst = os.path.join(a.out, OUT_FILE)
    with open(dst, 'wb') as f: f.write(data)
    langs = [l['Name'] for l in s['mLanguages']]
    print(f'done: {dst} {len(data) / 1e6:.2f} MB; {len(s["mTerms"])} terms x {len(langs)} languages; object {len(raw)} bytes '
          f'(sha256 {hashlib.sha256(raw).hexdigest()[:16]}); OnMissingTranslation={s["OnMissingTranslation"]} '
          f'_AllowUnloadingLanguages={s["_AllowUnloadingLanguages"]} CaseInsensitiveTerms={s["CaseInsensitiveTerms"]} '
          f'IgnoreDeviceLanguage={s["IgnoreDeviceLanguage"]} GoogleUpdateFrequency={s["GoogleUpdateFrequency"]}')
    print('languages:', ', '.join(f'{l["Name"]}[{l["Code"]}]{"" if l["Flags"] == 0 else " flags=" + str(l["Flags"])}' for l in s['mLanguages']))
    if a.sample:
        en = langs.index('English')
        cats = {}
        for t in s['mTerms']: cats[t['Term'].split('/')[0] if '/' in t['Term'] else ''] = cats.get(t['Term'].split('/')[0] if '/' in t['Term'] else '', 0) + 1
        print('categories:', ', '.join(f'{k or "(none)"}={v}' for k, v in sorted(cats.items(), key=lambda kv: -kv[1])))
        step = max(1, len(s['mTerms']) // a.sample)
        for t in s['mTerms'][::step][:a.sample]:
            print(f'  {t["Term"]!r} -> {t["Languages"][en]!r}')


if __name__ == '__main__':
    main()
