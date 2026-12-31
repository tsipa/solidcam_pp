"""Whole recorded SolidCAM programs through the post: tests/fixtures/recorded_cam_001..007.

Each recording is SolidCAM's own input for a real program (native trace, tests/fixtures/README.md).
support/recorded.py decompresses it in memory and replays every event through the tested GPP with
the session API, stopping at the first error. Per recording:

* posts_to_end_of_file (INDEPENDENT): the replay reaches @end_of_file without an error and nothing
  says POST ERROR. recorded_cam_004 does not today: its first job is face milling, which sends no
  wall_offset (PP-063, fixed by 2e7cc30; this test guards it).
* nc_matches_pin (CHARACTERIZATION): the replay ends where expected (at @end_of_file, or exactly at
  the stop of an open registry entry, support.recorded.KNOWN_STOPS), no POST ERROR, and the sha256
  of its normalized NC equals the pin in tests/fixtures/recorded_cam_nc_pins.json. A mismatch
  shows the first differing lines; regenerate the pins with
  python -m pp_tests.tools.recorded_pins --write [NAME ...] when the change is intended.

Across the recordings, compensation_at_the_control_runs_without_the_compressor (INDEPENDENT)
checks every G41/G42 of their NC against the compressor rule of tests/test_cycle832.py, and
g93_blocks_run_without_the_compressor (INDEPENDENT) every G93 block against the 4x rule there.

recorded_cam_001 (155k events: about 60 s and 2 GB) runs only with PP_RECORDED_ALL=1; the other
six take about 20 s. The replays run on the GPPL engine's session emulator
(pp_tests/gppl/session.py). reference_multijob is not replayed: recorded_cam_001 is the same
program recorded again with arc_size at 9 decimals (tests/fixtures/README.md).
"""
import os
import re
import unittest

from support import REGISTRY, covers
from support import recorded

ALL_ENV = 'PP_RECORDED_ALL'
SLOW = {'recorded_cam_001': '155k events, about 60 s and 2 GB'}


def replay_of(name):
    if name in SLOW and os.environ.get(ALL_ENV) != '1':
        raise unittest.SkipTest(f'{name} ({SLOW[name]}) runs with {ALL_ENV}=1')
    return recorded.replay(name)


def describe(errors):
    return '; '.join(f'event {index} @{event} ({job} {job_type}): {message}'
                     for index, event, job, job_type, message in errors)


def compensation_with_compressor(nc):
    """(G41/G42 selections, problems) of an NC program: a G41/G42 selected while the compressor is on
    (a CYCLE832 other than CYCLE832(0,0,1), or COMPSURF, since the last COMPOF), a CYCLE832, COMPOF
    or COMPSURF while G41/G42 is on, or COMPSURF without an active CYCLE832."""
    on, cycle, compressor, selections, problems = False, False, False, 0, []
    for number, line in enumerate(nc.splitlines(), 1):
        if line.startswith(('CYCLE832(', 'COMPOF', 'COMPSURF')):
            if on:
                problems.append(f'line {number}: {line} with compensation on')
            if line.startswith('CYCLE832('):
                cycle = compressor = not line.startswith('CYCLE832(0,0,1)')
            elif line.startswith('COMPSURF'):
                if not cycle:
                    problems.append(f'line {number}: COMPSURF without CYCLE832')
                compressor = True
            else:
                compressor = False
        words = re.findall(r'\bG4([012])\b', line)
        if words:
            if words[-1] != '0' and not on:
                selections += 1
                if compressor:
                    problems.append(f'line {number}: {line} selected with the compressor on')
            on = words[-1] != '0'
    return selections, problems


def g93_with_compressor(nc):
    """(G93 motion blocks, problems) of an NC program: a block that moves an axis in G93 while the
    compressor is on (a CYCLE832 other than CYCLE832(0,0,1), or COMPSURF, since the last COMPOF).
    Blocks without motion (a CYCLE832 call, ATOL[A], COMPOF) do not count, also while G93 is modal."""
    compressor, g93, blocks, problems = False, False, 0, []
    for number, line in enumerate(nc.splitlines(), 1):
        if line.startswith('CYCLE832('):
            compressor = not line.startswith('CYCLE832(0,0,1)')
        elif line.startswith('COMPSURF'):
            compressor = True
        elif line.startswith('COMPOF'):
            compressor = False
        words = re.findall(r'\bG9([34])\b', line)
        if words:
            g93 = words[-1] == '3'
        if g93 and re.search(r'(?:^|\s)(?:[XYZ]-?[\d.]|A=)', line):
            blocks += 1
            if compressor:
                problems.append(f'line {number}: {line} in G93 with the compressor on')
    return blocks, problems


def rotary_turns(nc):
    """The signed turns of the ACP/ACN words of an NC program, from the A position before each."""
    turns, position = [], None
    for mode, target in re.findall(r'\bA=(DC|ACP|ACN)\(([\d.]+)\)', nc):
        target = float(target)
        if mode != 'DC':
            turns.append((target - position) % 360 if mode == 'ACP' else -((position - target) % 360))
        position = target
    return turns


class RecordedReplayTests(unittest.TestCase):
    def assert_posts_to_end_of_file(self, name):
        result = replay_of(name)
        if result.errors:
            self.fail(f'{name} stopped: {describe(result.errors)}')
        self.assertEqual(result.last_event, 'end_of_file', name)
        self.assertEqual(result.post_errors, (), name)

    def assert_nc_matches_pin(self, name):
        result = replay_of(name)
        self.assertEqual(result.post_errors, (), name)
        stop = recorded.KNOWN_STOPS.get(name)
        if stop is None:
            self.assertEqual((result.errors, result.last_event), ((), 'end_of_file'),
                             f'{name} stopped: {describe(result.errors)}')
        else:
            defect_id, event, pattern = stop
            status = REGISTRY[defect_id].status
            self.assertEqual(status, 'open', f'{defect_id} is {status}: remove {name} from support.recorded.'
                                             'KNOWN_STOPS and regenerate its pin')
            self.assertEqual(len(result.errors), 1,
                             f'{name} must stop at {defect_id} (open), not: {describe(result.errors) or "no stop"}')
            _, stopped_at, _, _, message = result.errors[0]
            self.assertTrue(stopped_at == event and re.search(pattern, message),
                            f'{name} must stop at {defect_id} (@{event}: /{pattern}/), not: {describe(result.errors)}')
        pins = recorded.load_pins()
        self.assertIn(name, pins, f'no pin for {name}; run {recorded.REGENERATE} {name}')
        pin = pins[name]
        if recorded.make_pin(result)['sha256'] != pin['sha256']:
            self.fail(recorded.mismatch_message(name, pin, result))

    def test_recorded_cam_001_posts_to_end_of_file(self):
        """INDEPENDENT: SolidCAM's input of a real program (31 operations; the reference_multijob program
        recorded again) must post to @end_of_file without a POST ERROR."""
        self.assert_posts_to_end_of_file('recorded_cam_001')

    def test_recorded_cam_002_posts_to_end_of_file(self):
        """INDEPENDENT: SolidCAM's input of a real program must post to @end_of_file without a POST ERROR."""
        self.assert_posts_to_end_of_file('recorded_cam_002')

    def test_recorded_cam_003_posts_to_end_of_file(self):
        """INDEPENDENT: SolidCAM's input of a real program (drill jobs: G81, G83) must post to @end_of_file
        without a POST ERROR."""
        self.assert_posts_to_end_of_file('recorded_cam_003')

    @covers('PP-063')
    def test_recorded_cam_004_posts_to_end_of_file(self):
        """INDEPENDENT: SolidCAM's input of a real program must post to @end_of_file without a POST ERROR.
        Its face_milling jobs send no wall_offset/floor_offset (operation_001, the first job, and 002, 009,
        011), so their CYCLE832 type cannot come from them (PP-063, fixed by 2e7cc30: face and thread
        milling choose by feed type)."""
        self.assert_posts_to_end_of_file('recorded_cam_004')

    def test_recorded_cam_005_posts_to_end_of_file(self):
        """INDEPENDENT: SolidCAM's input of a real program must post to @end_of_file without a POST ERROR."""
        self.assert_posts_to_end_of_file('recorded_cam_005')

    def test_recorded_cam_006_posts_to_end_of_file(self):
        """INDEPENDENT: SolidCAM's input of a real program (one simultaneous 4x chamfering job, rotations
        in G93) must post to @end_of_file without a POST ERROR."""
        self.assert_posts_to_end_of_file('recorded_cam_006')

    def test_recorded_cam_007_posts_to_end_of_file(self):
        """INDEPENDENT: SolidCAM's input of a real program (15 operations, indexes at 0, 19.5, -70.5, 19.5
        and 109.5) must post to @end_of_file without a POST ERROR."""
        self.assert_posts_to_end_of_file('recorded_cam_007')

    def test_recorded_indexes_turn_the_shorter_way(self):
        """INDEPENDENT: geometry. No A word of the recorded programs with indexes turns more than half a
        turn (their simultaneous moves do not either). recorded_cam_007 turned 340.5, 270, 270 and
        270 degrees where 19.5, 90, 90 and 90 are enough."""
        names = ['recorded_cam_002', 'recorded_cam_005', 'recorded_cam_007']
        if os.environ.get(ALL_ENV) == '1':
            names.insert(0, 'recorded_cam_001')
        for name in names:
            with self.subTest(name):
                turns = rotary_turns(replay_of(name).nc)
                self.assertEqual([turn for turn in turns if abs(turn) > 180.001], [], name)
                if name == 'recorded_cam_007':
                    self.assertEqual([round(turn, 3) for turn in turns], [19.5, -90, 90, 90])

    def test_recorded_cam_001_nc_matches_pin(self):
        """CHARACTERIZATION: the NC of recorded_cam_001 is the pinned one."""
        self.assert_nc_matches_pin('recorded_cam_001')

    def test_recorded_cam_002_nc_matches_pin(self):
        """CHARACTERIZATION: the NC of recorded_cam_002 is the pinned one."""
        self.assert_nc_matches_pin('recorded_cam_002')

    def test_recorded_cam_003_nc_matches_pin(self):
        """CHARACTERIZATION: the NC of recorded_cam_003 is the pinned one."""
        self.assert_nc_matches_pin('recorded_cam_003')

    def test_recorded_cam_004_nc_matches_pin(self):
        """CHARACTERIZATION: the NC of recorded_cam_004 is the pinned one."""
        self.assert_nc_matches_pin('recorded_cam_004')

    def test_recorded_cam_005_nc_matches_pin(self):
        """CHARACTERIZATION: the NC of recorded_cam_005 is the pinned one."""
        self.assert_nc_matches_pin('recorded_cam_005')

    def test_recorded_cam_006_nc_matches_pin(self):
        """CHARACTERIZATION: the NC of recorded_cam_006 is the pinned one."""
        self.assert_nc_matches_pin('recorded_cam_006')

    def test_recorded_cam_007_nc_matches_pin(self):
        """CHARACTERIZATION: the NC of recorded_cam_007 is the pinned one."""
        self.assert_nc_matches_pin('recorded_cam_007')

    def test_g93_blocks_run_without_the_compressor(self):
        """INDEPENDENT: machine 2026-11-25 (tests/test_cycle832.py SimultaneousCompressorTests): under
        CYCLE832 the compressor ran short G93 rotation blocks 5x to 10x slower than 1/F, and with
        COMPOF after the call at 1/F. The NC of recorded_cam_006 (a real 4x program posted from it ran
        on the machine) and of the other recordings has no G93 block while the compressor is on."""
        names = ['recorded_cam_002', 'recorded_cam_003', 'recorded_cam_004', 'recorded_cam_005', 'recorded_cam_006']
        if os.environ.get(ALL_ENV) == '1':
            names.insert(0, 'recorded_cam_001')
        for name in names:
            with self.subTest(name):
                blocks, problems = g93_with_compressor(replay_of(name).nc)
                self.assertEqual(problems, [], name)
                if name in ('recorded_cam_002', 'recorded_cam_006'):
                    self.assertGreater(blocks, 0, name)

    def test_compensation_at_the_control_runs_without_the_compressor(self):
        """INDEPENDENT: machine 2026-11-01 (tests/test_cycle832.py): a pass with G41 selected while
        CYCLE832(0.01,1,1) had COMPSURF on stopped with alarm 10751, the same pass with COMPOF before
        its G41 block ran. Every G41/G42 of the recorded programs is selected with the compressor
        off, nothing switches it inside the window, and the compressor comes back only with a
        CYCLE832 call (or COMPSURF under one).
        recorded_cam_001..005 select compensation 20, 3, 10, 2 and 16 times (recorded_cam_006 never)."""
        for name in ('recorded_cam_001', 'recorded_cam_002', 'recorded_cam_003', 'recorded_cam_004',
                     'recorded_cam_005'):
            with self.subTest(name):
                selections, problems = compensation_with_compressor(replay_of(name).nc)
                self.assertEqual(problems, [], name)
                self.assertGreater(selections, 0, name)


if __name__ == '__main__':
    unittest.main()
