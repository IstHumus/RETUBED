"""PC: OnlineServices runs in its Offline state, without the brainCloud client (see port/REPAIRS.md #077). A PORT change.

OnlineServices.OnAwake adds a BrainCloudWrapper (the studio's account/leaderboard backend) and authenticates through
the platform. The port has no real brainCloud client yet (Rewind's rebuilt BrainCloud.dll: its static constructor
throws, so the added component rethrew TypeInitializationException every frame), and PCVRPlatform has no account to
authenticate with (#074). On a non-mobile platform OnlineServices now goes straight to its own AuthState.Offline
(BeginAuth returns unless NotInitialized), and OnApplicationQuit tolerates the missing wrapper. Replace when the
open-source brainCloud C# client and a PC account provider are wired in.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

REL = 'Footlong/Footlong/OnlineServices.cs'
s = read(REL)
if 'REPAIRS.md #077' in s:
    print('077: already applied'); raise SystemExit(0)
a = _anchor('A1:848:4:0:65:7ba244b201439b16:782af4473bef5647489286c8:782af4473bef5647489286c8')  # anchor: 4 line(s) of OnlineServices.cs, CG_RunCloudScript_d__36.OnAwake
b = _anchor('A1:863:3:0:90:58319ec2736eaf82:79e9559a40b6a78c9c5d9857:79e9559a40b6a78c9c5d9857')  # anchor: 3 line(s) of OnlineServices.cs, CG_RunCloudScript_d__36.OnApplicationQuit
assert s.count(_resolve(s, a)) == 1 and s.count(_resolve(s, b)) == 1, '077: anchors'
s = s.replace(_resolve(s, a), '''		protected override void OnAwake()
		{
			if (!Application.isMobilePlatform)
			{
				// PORT (port/REPAIRS.md #077): no brainCloud client / account provider on PC yet
				_state = AuthState.Offline;
				Debug.Log("[OnlineServices] PC: offline (no brainCloud client).");
				return;
			}
			if (_bcw == null)
			{''')
s = s.replace(_resolve(s, b), '''		private void OnApplicationQuit()
		{
			_bcw?.LogoutOnApplicationQuit(forgetUser: false); // PORT (#077): null when offline''')
write(REL, s)
print('077: OnlineServices offline on PC')
