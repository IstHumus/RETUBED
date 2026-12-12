"""Which FSB5 format the game's FMOD banks carry their sample data in (version, codec), per bank.

The sample data of every bank is an encrypted FSB5 ('SND ' chunk); FMOD: plain = bitreverse(byte) ^ key[i % len].
Only the 0x3C-byte header is decrypted, in memory; the key (fmod_key.read_key) is never printed or written.
FSB5 header: 'FSB5', version, numSamples, sampleHeadersSize, nameTableSize, dataSize, mode (codec), ...
usage: python fsb_info.py [container]
"""
import os, struct, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fmod_key import read_key, REV
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', '_analysis', 'asset_spike'))
from hdog import manifest
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'port')); import gamever

CODECS = {0: 'NONE', 1: 'PCM8', 2: 'PCM16', 3: 'PCM24', 4: 'PCM32', 5: 'PCMFLOAT', 6: 'GCADPCM', 7: 'IMAADPCM', 8: 'VAG',
          9: 'HEVAG', 10: 'XMA', 11: 'MPEG', 12: 'CELT', 13: 'AT9', 14: 'XWMA', 15: 'VORBIS', 16: 'FADPCM', 17: 'OPUS'}

container = sys.argv[1] if len(sys.argv) > 1 else gamever.CONTAINER
key = read_key(container=container).encode('latin1')
n = len(key)
summary = collections.Counter()
with open(container, 'rb') as f:
    for e in manifest(container):
        if e['fourcc'] != 'FMBK':
            continue
        f.seek(e['off']); bank = f.read(e['size'])
        j = bank.find(b'SND ')
        if j < 0:
            print(f"{e['name']:<40} no sample data"); continue
        size = struct.unpack_from('<I', bank, j + 4)[0]
        body = bank[j + 8:j + 8 + size]
        k = 0
        while k < len(body) and body[k] == 0: k += 1
        enc = body[k:k + 0x3C]
        head = bytes(REV[enc[i]] ^ key[i % n] for i in range(len(enc)))
        if head[:4] != b'FSB5':
            print(f"{e['name']:<40} header does not decrypt"); continue
        ver, ns, shs, nts, ds, mode = struct.unpack_from('<6I', head, 4)
        codec = CODECS.get(mode, f'?{mode}')
        summary[(ver, codec)] += 1
        print(f"{e['name']:<40} FSB5 v{ver} samples {ns:5} codec {codec} data {ds / 1e6:.1f} MB")
print('summary:', dict(summary))
