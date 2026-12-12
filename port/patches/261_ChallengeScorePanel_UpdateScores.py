"""ChallengeScorePanel.UpdateScores re-lifted from the machine code (Rewind left `throw null` as the whole MoveNext).
RUNTIME. Recovered code, no PORT change.

Why it matters: the panel shows a challenge's leaderboard next to the challenge description (ChallengePanel's fade-in
tween calls _scorePanel.SetChallenge at t >= 0.5; ChallengeSelectionPanel.SetIpsecMode / RefreshPanel and
Challenge_Manager.UpdateScores call it too). SetChallenge -> RefreshScores -> UpdateScores, and the `throw null`
escaped AsyncTaskMethodBuilder.Start, so on PC every challenge selection threw NullReferenceException out of the
tween callback (the description panel's alpha never reached 1, `showedScore` was never set) and out of
SetIpsecMode / RefreshPanel before UpdateChallenge ran.

<UpdateScores>d__15.MoveNext (0x4FFB1C4..0x4FFBB98), fields: panel +0x20 _globalLeaderboardEntries, +0x28
_friendsLeaderboardEntries, +0x30 _useDummyData, +0x50 _challenge, +0x60 _showDebugText, +0x68 _debugText, +0x78
_ipsecMode; ChallengeDefinition +0x18 id (LocalizedString), +0x3C isIpsec; LeaderboardScores +0x10 GlobalTopScores,
+0x18 GlobalRelativeScores, +0x20 FriendsScores. The try regions are read from the function's LSDA call-site table
(.gcc_except_table via .eh_frame_hdr; inner landing pad 0x4FFB7EC, outer 0x4FFBADC):
  * outside the inner try (pads 0x4FFB77C / 0x4FFB760 / 0x4FFB780 -> outer): `if (_useDummyData)
    { Debug.Log("!USING DUMMY DATA!"); PopulateDummyData(); return; }` (0x4FFB27C..0x4FFB2B8).
  * inner try, from `_debugText.gameObject.SetActive(false)` (0x4FFB2D4, pad 0x4FFB784 -> inner):
    if (!OnlineServices.IsLoggedIn) throw new AccessViolationException("Not logged into OnlineServices!") (0x4FFB6C4,
    pad 0x4FFB750 -> inner); name = _challenge.id.ToString().Split('/') last element, + _ipsecMode.ToString() when
    isIpsec; await OnlineServices.GetLeaderboardScores("challenge_" + name, SortOrder 0 = HIGH_TO_LOW, 10)
    (0x4FFB3C8, w1 = 0, w2 = 0xA); global = GlobalRelativeScores unless null or empty, then GlobalTopScores
    (0x4FFB414..0x4FFB424); for i < _globalLeaderboardEntries.Length: i < global.Length -> entry active + SetEntry,
    else inactive; then the friends loop - whose bound is _globalLeaderboardEntries.Length as well (0x4FFB5B4 reloads
    panel+0x20 for the loop test; the studio's code), indexing _friendsLeaderboardEntries and FriendsScores;
    FadeInPanel().
  * catch, class slot 0xA3EF0F0 (OperationCanceledException, as in #172): Debug.Log("ChallengeScorePanel: Score
    update canceled due to challenge change.").
  * catch, slot 0xA3C37C8 (System.Exception): Debug.Log("ChallengeScorePanel: Error updating scores: " + ex.Message)
    (Exception vtable slot 5 = get_Message); if (_showDebugText) { _debugText.gameObject.SetActive(true);
    _debugText.text = "Error updating scores: " + ex.Message } (TMP_Text slot 66 = set_text); foreach friends entry,
    then foreach global entry: SetActive(false); FadeInPanel().
  * outer: the compiler's catch -> builder.SetException (0x4FFBB50).
Offline (Quest without network, and PC): IsLoggedIn is false, so the panel logs "Error updating scores: Not logged
into OnlineServices!", hides every entry and fades in empty - what the Quest shows with no connection.
The kick-off (0x4FFABEC) stores only `this` (no cts field), so RefreshScores' argument is irrelevant.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, remove_type, replace_method

TAG = '// REPAIRED (port/REPAIRS.md #261)'
P = 'Footlong/Footlong/Challenge/ChallengeSelection/ChallengeScorePanel.cs'
if not os.path.exists(path(P)):
    print('261: no Footlong in the tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print('261: already applied'); sys.exit(0)
DECL = 'private struct CG_UpdateScores_d__15 : IAsyncStateMachine'
if s.count(DECL) != 1:
    raise SystemExit(f'261: state machine x{s.count(DECL)}')
if s.count('throw null;') != 1:
    raise SystemExit('261: expected the single `throw null` MoveNext')

NEW = f'''		private async Task UpdateScores(CancellationTokenSource cts)
		{{
			{TAG}: re-lifted from <UpdateScores>d__15.MoveNext (0x4FFB1C4); try regions from its LSDA
			if (_useDummyData)
			{{
				UnityEngine.Debug.Log("!USING DUMMY DATA!");
				PopulateDummyData();
				return;
			}}
			try
			{{
				_debugText.gameObject.SetActive(value: false);
				if (!OnlineServices.IsLoggedIn)
				{{
					throw new AccessViolationException("Not logged into OnlineServices!");
				}}
				string[] array = _challenge.id.ToString().Split('/');
				string text = array[array.Length - 1];
				if (_challenge.isIpsec)
				{{
					text += _ipsecMode.ToString();
				}}
				LeaderboardScores scores = await OnlineServices.GetLeaderboardScores("challenge_" + text, global::BrainCloud.BrainCloudSocialLeaderboard.SortOrder.HIGH_TO_LOW, 10);
				LeaderboardEntry[] globalScores = scores.GlobalRelativeScores;
				if (globalScores == null || globalScores.Length == 0)
				{{
					globalScores = scores.GlobalTopScores;
				}}
				LeaderboardEntry[] friendsScores = scores.FriendsScores;
				for (int i = 0; i < _globalLeaderboardEntries.Length; i++)
				{{
					if (i < globalScores.Length)
					{{
						_globalLeaderboardEntries[i].gameObject.SetActive(value: true);
						_globalLeaderboardEntries[i].SetEntry(globalScores[i]);
					}}
					else
					{{
						_globalLeaderboardEntries[i].gameObject.SetActive(value: false);
					}}
				}}
				for (int j = 0; j < _globalLeaderboardEntries.Length; j++) {TAG}: the bound is the global entries' length (0x4FFB5B4), as shipped
				{{
					if (j < friendsScores.Length)
					{{
						_friendsLeaderboardEntries[j].gameObject.SetActive(value: true);
						_friendsLeaderboardEntries[j].SetEntry(friendsScores[j]);
					}}
					else
					{{
						_friendsLeaderboardEntries[j].gameObject.SetActive(value: false);
					}}
				}}
				FadeInPanel();
			}}
			catch (OperationCanceledException)
			{{
				UnityEngine.Debug.Log("ChallengeScorePanel: Score update cancelled due to challenge change.");
			}}
			catch (Exception ex)
			{{
				UnityEngine.Debug.Log("ChallengeScorePanel: Error updating scores: " + ex.Message);
				if (_showDebugText)
				{{
					_debugText.gameObject.SetActive(value: true);
					_debugText.text = "Error updating scores: " + ex.Message;
				}}
				ChallengeLeaderboardEntry[] friendsLeaderboardEntries = _friendsLeaderboardEntries;
				foreach (ChallengeLeaderboardEntry entry in friendsLeaderboardEntries)
				{{
					entry.gameObject.SetActive(value: false);
				}}
				ChallengeLeaderboardEntry[] globalLeaderboardEntries = _globalLeaderboardEntries;
				foreach (ChallengeLeaderboardEntry entry2 in globalLeaderboardEntries)
				{{
					entry2.gameObject.SetActive(value: false);
				}}
				FadeInPanel();
			}}
		}}
'''
s = remove_type(s, DECL)
try:
    s = replace_method(s, r'private Task UpdateScores\(CancellationTokenSource cts\)', NEW)
except KeyError as e:
    raise SystemExit(f'261: kick-off: {e}')
write(P, s)
print('261: ChallengeScorePanel.UpdateScores re-lifted (offline: error text, entries hidden, panel fades in)')
