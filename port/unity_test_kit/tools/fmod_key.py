"""Find the FMOD Studio bank encryption key in the game's own data, in memory only (never printed or written).

The first 4 key bytes follow from any bank's encrypted FSB5 header (FMOD: plain = bitreverse(byte) ^ key[i % len]);
the full key is the length-prefixed string starting with them in the FMOD settings asset (resources.assets).
Verified by decrypting the whole FSB5 header (version field must be 1).
"""
import io, os, sys, struct, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
REV = bytes(int(f'{b:08b}'[::-1], 2) for b in range(256))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'port')); import gamever  # game build (port/gamever.py)
DEFAULT_APK = gamever.APK

def _first_bank_fsb(container):
    sys.path.insert(0, os.path.join(HERE, '..', '..', '..', '_analysis', 'asset_spike'))
    from hdog import manifest
    with open(container, 'rb') as f:
        for e in manifest(container):
            if e['fourcc'] != 'FMBK' or e['size'] < 4096: continue
            f.seek(e['off']); bank = f.read(e['size'])
            j = bank.find(b'SND ')
            if j < 0: continue
            body = bank[j + 8:j + 8 + struct.unpack_from('<I', bank, j + 4)[0]]
            k = 0
            while k < len(body) and body[k] == 0: k += 1
            return body[k:k + 64]
    raise RuntimeError('no bank with sample data found')

def read_key(apk=DEFAULT_APK, container=None):
    import UnityPy
    UnityPy.config.FALLBACK_UNITY_VERSION = '6000.3.3f1'
    container = container or gamever.CONTAINER
    enc = _first_bank_fsb(container)
    prefix = bytes(REV[enc[i]] ^ b'FSB5'[i] for i in range(4))
    data = zipfile.ZipFile(apk).read('assets/bin/Data/data.unity3d')
    for o in UnityPy.load(io.BytesIO(data)).objects:
        if o.type.name != 'MonoBehaviour': continue
        raw = o.get_raw_data(); i = raw.find(prefix)
        while i >= 4:
            n = struct.unpack_from('<I', raw, i - 4)[0]
            key = raw[i:i + n]
            if 4 <= n <= 256:
                head = bytes(REV[enc[j]] ^ key[j % n] for j in range(0x3C))
                if head[:4] == b'FSB5' and struct.unpack_from('<I', head, 4)[0] == 1:
                    return key.decode('latin1')
            i = raw.find(prefix, i + 1)
    raise RuntimeError('FMOD key not found')

if __name__ == '__main__':
    k = read_key(); print(f'FMOD key found and verified ({len(k)} chars). Not printed.')
