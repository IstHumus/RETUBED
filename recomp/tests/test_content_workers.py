"""The content conversion's choice of workers and its hold-back while memory is short
(port/unity_test_kit/tools/build_test_content.py: default_jobs, transcode_all).

Run: python -m unittest discover -s recomp/tests
"""
import os
import sys
import unittest

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'port', 'unity_test_kit', 'tools'))
try:
    import build_test_content as B  # noqa: E402
except Exception as e:  # noqa: BLE001  (the tool needs UnityPy and a content container reader)
    B, WHY = None, str(e)

GB = 2**30


class FakeResult:
    def __init__(self, pool, job):
        self.pool, self.job, self.done = pool, job, False

    def ready(self):
        return self.done

    def wait(self, timeout=None):
        self.done = True
        self.pool.running.discard(self.job)

    def get(self):
        self.wait()
        return self.job


class FakePool:
    """entries stay 'in work' until their result is taken"""
    def __init__(self):
        self.running, self.most = set(), 0

    def apply_async(self, fn, args):
        self.running.add(args[0])
        self.most = max(self.most, len(self.running))
        return FakeResult(self, args[0])


@unittest.skipIf(B is None, 'build_test_content.py cannot be imported here')
class WorkerTests(unittest.TestCase):
    def test_jobs_follow_free_memory(self):
        self.assertEqual(B.default_jobs(free=74 * GB, cores=16), 16)
        self.assertEqual(B.default_jobs(free=int(7.3 * GB), cores=16), 7)
        self.assertEqual(B.default_jobs(free=3 * GB, cores=16), 1)
        self.assertEqual(B.default_jobs(free=1 * GB, cores=16), 1)
        self.assertEqual(B.default_jobs(free=64 * GB, cores=4), 4)

    def test_order_is_kept_and_work_is_bounded(self):
        pool = FakePool()
        got = list(B.transcode_all(pool, 4, list(range(100)), 3 * GB, free=lambda: 50 * GB, note=lambda *a, **k: None))
        self.assertEqual(got, list(range(100)))
        self.assertEqual(pool.most, 16, '4 * jobs in work or queued')

    def test_low_memory_holds_new_entries_back(self):
        pool, notes = FakePool(), []
        got = list(B.transcode_all(pool, 4, list(range(50)), 3 * GB, free=lambda: 1 * GB,
                                   note=lambda *a, **k: notes.append(a[0])))
        self.assertEqual(got, list(range(50)))
        self.assertEqual(pool.most, 1, 'one entry at a time while memory is short')
        self.assertEqual(len(notes), 1, 'said once')

    def test_large_bundles_are_counted_against_the_budget(self):
        big = ('scene', 'UABP', 0, 33 << 20)
        small = ('prop', 'UABP', 0, 100 << 10)
        self.assertGreater(B.entry_cost(big), 2 * GB)
        self.assertLess(B.entry_cost(small), GB // 4)
        self.assertEqual(B.work_budget(free=int(7.3 * GB)), int(5.3 * GB))
        self.assertIsNone(B.work_budget(free=0))

        class CostPool(FakePool):
            def __init__(self):
                super().__init__(); self.cost = 0; self.most_cost = 0
            def apply_async(self, fn, args):
                r = super().apply_async(fn, args)
                self.most_cost = max(self.most_cost, sum(B.entry_cost(j) for j in self.running))
                return r
        work = [(f's{i}', 'UABP', i, small[3]) for i in range(6)] \
            + [(f'b{i}', 'UABP', i, big[3]) for i in range(5)] + [(f't{i}', 'UABP', i, small[3]) for i in range(6)]
        pool = CostPool()
        got = list(B.transcode_all(pool, 8, work, 3 * GB, free=lambda: 50 * GB, note=lambda *a, **k: None,
                                   budget=int(5.3 * GB)))
        self.assertEqual(got, work)
        self.assertLessEqual(pool.most_cost, int(5.3 * GB), 'two of the large ones at most, never all five')
        # one entry larger than the whole budget still runs (alone)
        pool = CostPool()
        self.assertEqual(list(B.transcode_all(pool, 4, [big, big], 0, budget=GB)), [big, big])
        self.assertEqual(pool.most, 1)

    def test_unknown_memory_changes_nothing(self):
        pool = FakePool()
        got = list(B.transcode_all(pool, 2, list(range(10)), 3 * GB, free=lambda: None, note=lambda *a, **k: None))
        self.assertEqual(got, list(range(10)))
        self.assertEqual(pool.most, 8)


if __name__ == '__main__':
    unittest.main()
