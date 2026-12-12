"""OnlineServices.SendLeaderboardScore / SendDynamicLeaderboardScore with no brainCloud wrapper: return as an offline
Quest does in effect (nothing posted, onComplete not called) instead of a NullReferenceException. RUNTIME, PORT.
After 077.

On Quest, OnlineServices.OnAwake (0x4D2DB68) always creates the BrainCloudWrapper (no network test: new GameObject
"BrainCloudWrapper", AddComponent, Init(Interface.DispatcherURL, secret, "15821", version) - 0x4D2DD80), so `_bcw` is
never null there, online or not. SendDynamicLeaderboardScore (0x4D2E0AC) and SendLeaderboardScore (0x4D2DED8) read
`_bcw.LeaderboardService` with only IL2CPP's null check (cbz x0 -> throw, 0x4D2E190) and hand the request to
brainCloud's queue with a success lambda that logs "Posted score ..." and calls onComplete
(<SendDynamicLeaderboardScore>b__0, 0x4D427B0) and a failure lambda that only logs (b__30_1, 0x4D41F48). With no
network and no session the request cannot succeed, so on an offline Quest: no exception, nothing posted, onComplete is
never called.

#077 (PORT) runs OnlineServices in its own AuthState.Offline on PC without creating the wrapper (the brainCloud
client is Rewind's stub, its static constructor throws). Since then both methods threw NullReferenceException on PC.
The callers that matter:
  * Challenge_Manager.CompleteChallenge (0x4C11028) calls SendDynamicLeaderboardScore("challenge_<id>", score,
    onComplete: UpdateScores) BEFORE it saves the challenge score and medals, awards XP, shows the toast, completes the
    challenges work order and starts TeleportAfterScoreCardDismissal. On PC all of that was skipped at the end of every
    challenge.
  * DailyRun.DailyRunExtension.OnRunFinished (0x506FE4C) - a daily run cannot be started offline (see the report), so
    only reachable with a daily run saved in progress.
PORT: when `_bcw` is null (only on PC, see #077) both methods log one line and return; onComplete is not called, as
on an offline Quest. The brainCloud failure callback's exact status/code text on Quest is not reproduced.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

TAG = '// REPAIRED (port/REPAIRS.md #260)'
P = 'Footlong/Footlong/OnlineServices.cs'
if not os.path.exists(path(P)):
    print('260: no Footlong in the tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print('260: already applied'); sys.exit(0)


def once(old, new, what):
    global s
    if s.count(old) != 1:
        raise SystemExit(f'260: {what}: expected once, found {s.count(old)}')
    s = s.replace(old, new)


GUARD = '''			if (_bcw == null) {tag}: PORT - no brainCloud wrapper on PC (#077); an offline Quest posts nothing and never calls onComplete
			{{
				Debug.Log("[OnlineServices] Offline: {what} for leaderboard " + leaderboardId + " not sent.");
				return;
			}}
'''
once('''		public static void SendLeaderboardScore(string leaderboardId, long score, Action onComplete)
		{
''', '''		public static void SendLeaderboardScore(string leaderboardId, long score, Action onComplete)
		{
''' + GUARD.format(tag=TAG, what='score'), 'SendLeaderboardScore')
once('''		public static void SendDynamicLeaderboardScore(BraincloudLeaderboardConfig config, string leaderboardId, long score, Action onComplete)
		{
''', '''		public static void SendDynamicLeaderboardScore(BraincloudLeaderboardConfig config, string leaderboardId, long score, Action onComplete)
		{
''' + GUARD.format(tag=TAG, what='score (dynamic)'), 'SendDynamicLeaderboardScore')
write(P, s)
print('260: OnlineServices - leaderboard submits return when there is no brainCloud wrapper (PC offline)')
