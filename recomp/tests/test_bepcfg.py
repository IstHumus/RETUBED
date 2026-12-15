"""recomp/release/bepcfg.py (BepInEx config files read and written in place) and the Mods page's plugin settings
through gui.py (mods settings ID [CHANGES]), and the console window (mods console on|off, the one-time change of
installs from before 0.2.14, the test switch). Nothing here opens a window or starts the game."""
import base64
import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
import bepcfg as B  # noqa: E402
import gui as G  # noqa: E402
import modman as MM  # noqa: E402
from modman import T  # noqa: E402
import mods as M  # noqa: E402
import modman_fixtures as F  # noqa: E402
import test_headset as TH  # noqa: E402
import test_mods as TM  # noqa: E402
import test_modman as TMM  # noqa: E402

H = G.H

# a plugin's file as BepInEx 5 writes it (CRLF), with one of each kind of entry
SAMPLE = '\r\n'.join([
    '## Settings file was created by plugin Friendly 45 Range v1.0.0',
    '## Plugin GUID: test.friendly',
    '',
    '[General]',
    '',
    '## Where the first game is installed.',
    '# Setting type: String',
    '# Default value: ',
    'H3VRPath = C:\\Games\\H3VR',
    '',
    '## Turns the range on.',
    '## A second line.',
    '# Setting type: Boolean',
    '# Default value: true',
    'Enabled = true',
    '',
    '## How many targets.',
    '# Setting type: Int32',
    '# Default value: 5',
    '# Acceptable value range: From 1 to 20',
    'Targets = 5',
    '',
    '[Look]',
    '',
    '## How fast.',
    '# Setting type: Single',
    '# Default value: 1.5',
    'Speed = 1.5',
    '',
    '## Which side.',
    '# Setting type: Side',
    '# Default value: Left',
    '# Acceptable values: Left, Right, Both',
    'Side = Right',
    '',
    '## Which levels.',
    '# Setting type: LogLevel',
    '# Default value: Fatal, Error',
    '# Acceptable values: None, Fatal, Error, All',
    '# Multiple values can be set at the same time by separating them with , (e.g. Debug, Warning)',
    'Levels = Fatal, Error',
    '',
    '## A color.',
    '# Setting type: Color',
    '# Default value: FFFFFFFF',
    'Tint = FF0000FF',
    '',
    '## A name.',
    '# Setting type: String',
    '# Default value: Range',
    'Title = My range  ',
    '',
])


def entry(text, key):
    return next(e for e in B.parse(text)[1] if e['key'] == key)


class ParseTest(unittest.TestCase):
    def test_entries_and_their_comments(self):
        _, es = B.parse(SAMPLE)
        self.assertEqual([(e['section'], e['key']) for e in es],
                         [('General', 'H3VRPath'), ('General', 'Enabled'), ('General', 'Targets'), ('Look', 'Speed'),
                          ('Look', 'Side'), ('Look', 'Levels'), ('Look', 'Tint'), ('Look', 'Title')])
        e = entry(SAMPLE, 'Enabled')
        self.assertEqual((e['type'], e['default'], e['description'], e['raw']),
                         ('Boolean', 'true', ['Turns the range on.', 'A second line.'], 'true'))
        self.assertEqual(entry(SAMPLE, 'Targets')['range'], ('1', '20'))
        self.assertEqual(entry(SAMPLE, 'Side')['choices'], ['Left', 'Right', 'Both'])
        self.assertEqual(entry(SAMPLE, 'H3VRPath')['default'], '')
        self.assertEqual(entry(SAMPLE, 'Title')['raw'], 'My range', 'trimmed as BepInEx trims')

    def test_each_editor_kind(self):
        kinds = {e['key']: e['kind'] for e in B.parse(SAMPLE)[1]}
        self.assertEqual(kinds, {'H3VRPath': 'folder', 'Enabled': 'bool', 'Targets': 'int', 'Speed': 'number',
                                 'Side': 'choice', 'Levels': 'text', 'Tint': 'text', 'Title': 'text'})
        for key in ('GameFolder', 'DataDir', 'SaveDirectory', 'h3vrpath'):
            text = f'[A]\n# Setting type: String\n{key} = x\n'
            self.assertEqual(entry(text, key)['kind'], 'folder', key)
        self.assertEqual(entry('[A]\n# Setting type: Int32\nPath = 3\n', 'Path')['kind'], 'int', 'a number named Path')
        self.assertEqual(entry('[A]\nNoComments = 3\n', 'NoComments')['kind'], 'text', 'no type: a text box')
        self.assertEqual(entry('[A]\n# Setting type: Int32\n# Acceptable values: 1, 2, 4\nN = 2\n', 'N')['kind'], 'choice')

    def test_what_bepinex_skips_is_skipped(self):
        text = 'junk line\n= no key\n[S]\n\n  # indented comment\n  Key   =   spaced value   \n[]\nTop = 1\nKey = again\n'
        _, es = B.parse(text)
        self.assertEqual([(e['section'], e['key'], e['raw']) for e in es],
                         [('S', 'Key', 'spaced value'), ('', 'Top', '1'), ('', 'Key', 'again')])

    def test_a_key_twice_counts_once_the_last(self):
        _, es = B.parse('[S]\nA = 1\nB = 2\nA = 3\n')
        self.assertEqual([(e['key'], e['raw'], e['line']) for e in es], [('B', '2', 2), ('A', '3', 3)])

    def test_the_comment_block_is_only_the_one_right_above(self):
        e = entry('[S]\n## old\n# Setting type: Boolean\n\nKey = x\n', 'Key')
        self.assertEqual((e['type'], e['description']), ('', []))

    def test_strings_read_as_bepinex_reads_them(self):
        self.assertEqual(B.read_string('C:\\Games\\new'), 'C:\\Games\\new', 'a drive path is kept')
        self.assertEqual(B.read_string('C:\\\\Games\\\\x'), 'C:\\Games\\x')
        self.assertEqual(B.read_string('a\\tb\\q\\'), 'a\tb\\q\\')
        self.assertEqual(B.read_string('say \\"hi\\"'), 'say "hi"')
        for s in ('C:\\Games\\H3VR', '\\\\server\\share\\H3VR', 'D:\\new\\table', 'tab\there', 'quote"s', 'x\\', '',
                  'E:\\\\double'):
            w = B.write_string(s)
            self.assertEqual(B.read_string(w), s, (s, w))
            self.assertNotIn('\n', w)
        self.assertEqual(B.write_string('C:\\Games\\H3VR'), 'C:\\Games\\H3VR', 'as BepInEx writes it')


class WriteTest(unittest.TestCase):
    def test_nothing_changed_is_the_same_bytes(self):
        for text in (SAMPLE, SAMPLE.replace('\r\n', '\n'), SAMPLE.replace('\r\n', '\r'), SAMPLE.rstrip('\r\n')):
            lines, _ = B.parse(text)
            self.assertEqual(''.join(b + n for b, n in lines), text)
            values = {e['ref']: B.value_of(e) for e in B.parse(text)[1]}
            new, written, missing = B.apply(text, values)
            self.assertEqual((new, written, missing), (text, [], []))
        bom, text = B.decode(b'\xef\xbb\xbf[S]\r\nA = \xff\xfe\r\n')
        self.assertEqual(B.encode(bom, B.apply(text, {})[0]), b'\xef\xbb\xbf[S]\r\nA = \xff\xfe\r\n')

    def test_one_value_changed_keeps_everything_else(self):
        e = entry(SAMPLE, 'Targets')
        new, written, _ = B.apply(SAMPLE, {e['ref']: '12'})
        self.assertEqual(written, [e['ref']])
        self.assertEqual(new, SAMPLE.replace('Targets = 5', 'Targets = 12'))
        text = '[S]\n  Key\t=\t old \t\n'
        new, _, _ = B.apply(text, {entry(text, 'Key')['ref']: 'new'})
        self.assertEqual(new, '[S]\n  Key\t=\t new \t\n', 'spaces around the value stay')
        text = '[S]\r\nEmpty =\r\nAlso = \r\n'
        new, _, _ = B.apply(text, {entry(text, 'Empty')['ref']: 'a', entry(text, 'Also')['ref']: 'b'})
        self.assertEqual(new, '[S]\r\nEmpty = a\r\nAlso = b\r\n')

    def test_each_kind_is_written_as_bepinex_reads_it(self):
        refs = {e['key']: e['ref'] for e in B.parse(SAMPLE)[1]}
        new, _, _ = B.apply(SAMPLE, {refs['Enabled']: 'False', refs['Speed']: '-2.25e1', refs['Side']: 'both',
                                     refs['H3VRPath']: '\\\\nas\\games\\H3VR', refs['Title']: 'Line\nbreak',
                                     refs['Levels']: 'All'})
        got = {e['key']: e['raw'] for e in B.parse(new)[1]}
        self.assertEqual(got['Enabled'], 'false')
        self.assertEqual(got['Speed'], '-2.25e1')
        self.assertEqual(got['Side'], 'Both', 'the listed spelling')
        self.assertEqual(B.read_string(got['H3VRPath']), '\\\\nas\\games\\H3VR')
        self.assertEqual(got['Title'], 'Line\\nbreak')
        self.assertEqual(got['Levels'], 'All')

    def test_invalid_values_are_refused_and_nothing_is_written(self):
        refs = {e['key']: e['ref'] for e in B.parse(SAMPLE)[1]}
        for key, value, reason in (('Targets', '2.5', 'whole'), ('Targets', 'ten', 'whole'), ('Targets', '21', 'range'),
                                   ('Targets', '0', 'range'), ('Speed', 'fast', 'number'), ('Speed', 'nan', 'number'),
                                   ('Side', 'Up', 'choice'), ('Enabled', 'yes', 'choice'), ('Tint', 'a\nb', 'one_line')):
            with self.assertRaises(B.Invalid) as c:
                B.apply(SAMPLE, {refs['Speed']: '3', refs[key]: value})
            self.assertEqual(c.exception.reason, reason, (key, value))
        text = '[S]\n# Setting type: Byte\nB = 1\n'
        with self.assertRaises(B.Invalid):
            B.apply(text, {entry(text, 'B')['ref']: '256'})

    def test_a_value_written_by_hand_outside_the_list_is_kept_unless_changed(self):
        text = SAMPLE.replace('Side = Right', 'Side = Sideways')
        e = entry(text, 'Side')
        self.assertEqual(B.apply(text, {e['ref']: 'Sideways'})[0], text)
        self.assertEqual(B.apply(text, {e['ref']: 'Left'})[0], SAMPLE.replace('Side = Right', 'Side = Left'))

    def test_defaults(self):
        es = B.parse(SAMPLE)[1]
        changes = {e['ref']: B.default_of(e) for e in es if B.default_of(e) is not None}
        new, written, _ = B.apply(SAMPLE, changes)
        got = {e['key']: e['raw'] for e in B.parse(new)[1]}
        self.assertEqual(got, {'H3VRPath': '', 'Enabled': 'true', 'Targets': '5', 'Speed': '1.5', 'Side': 'Left',
                               'Levels': 'Fatal, Error', 'Tint': 'FFFFFFFF', 'Title': 'Range'})
        self.assertIn('H3VRPath = \r\n', new)
        self.assertNotIn(entry(SAMPLE, 'Enabled')['ref'], written, 'already the default: the line is not touched')

    def test_unknown_refs_are_skipped(self):
        new, written, missing = B.apply(SAMPLE, {'0123456789abcdef': 'x'})
        self.assertEqual((new, written, missing), (SAMPLE, [], ['0123456789abcdef']))

    def test_set_value_in_place_or_added(self):
        text = '[Logging.Console]\r\n\r\n## Enables\r\n# Setting type: Boolean\r\nEnabled = false\r\n\r\n[Logging.Disk]\r\nEnabled = true\r\n'
        self.assertEqual(B.set_value(text, 'Logging.Console', 'Enabled', 'true'),
                         text.replace('Enabled = false', 'Enabled = true'))
        self.assertEqual(B.set_value(text, 'Logging.Console', 'Enabled', 'false'), text, 'already so: the same text')
        added = B.set_value('[Logging.Console]\r\nLogLevels = All\r\n\r\n[Other]\r\nX = 1\r\n', 'Logging.Console',
                            'Enabled', 'true', add=['# Setting type: Boolean'])
        self.assertEqual(added, '[Logging.Console]\r\nLogLevels = All\r\n\r\n# Setting type: Boolean\r\nEnabled = true\r\n'
                                '\r\n[Other]\r\nX = 1\r\n')
        self.assertEqual(B.set_value('[Other]\nX = 1', 'Logging.Console', 'Enabled', 'true'),
                         '[Other]\nX = 1\n\n[Logging.Console]\n\nEnabled = true\n')
        self.assertEqual(B.set_value('', 'Logging.Console', 'Enabled', 'true'), '[Logging.Console]\r\n\r\nEnabled = true\r\n')

    def test_malformed_input_never_raises(self):
        for text in ('', '\r', '\n\n\n', '[', ']', '=', '==', '[[]]', '#', '## \x00\x1b[31m', 'a=b=c', '\ufeff[S]\nA=1',
                     '[S]\n' + 'k' * 100000 + ' = v\n', '\u202e[S]\nKey\u200b = v\u0000\n', '\udcff = \udcfe\n',
                     '# Setting type: Int32\n# Acceptable value range: From x to \nN = 1\n',
                     '# Setting type: Int32\n# Acceptable value range: From 5 to 1\nN = 3\n',
                     '# Acceptable values: ,,,\nC = 1\n'):
            lines, es = B.parse(text)
            self.assertEqual(''.join(b + n for b, n in lines), text)
            for e in es:
                B.value_of(e)
                B.default_of(e)
                try:
                    B.apply(text, {e['ref']: '1'})
                except B.Invalid:
                    pass


# ------------------------------------------------------------------------------------------------- through gui.py
def changes(pairs):
    return base64.b64encode(json.dumps([list(p) for p in pairs]).encode('utf-8')).decode('ascii')


class SettingsTest(TMM.ModmanTest):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(H, 'game_running', lambda: None)
        p.start()
        self.addCleanup(p.stop)
        self.on()
        self.install(self.put('Friendly.dll', F.plugin('Friendly', 'test.friendly')))
        self.cfg = os.path.join(self.bep, 'config', 'test.friendly.cfg')

    def settings(self, *more, ok=True):
        r = self.run_cmd('mods', 'settings', 'bepinex:test.friendly', *more)
        self.assertEqual(r['ok'], ok, r)
        return r

    def test_no_file_yet(self):
        s = self.settings()['settings']
        self.assertEqual((s['exists'], s['entries'], s['message'], s['can_save']),
                         (False, [], T('settings_none'), False))
        self.assertEqual(s['name'], 'Friendly')
        r = self.settings(changes([('x', 'y')]), ok=False)
        self.assertEqual(r['lines'], [T('settings_none')])

    def test_shown_saved_and_unchanged(self):
        TH.put(self.cfg, SAMPLE.encode())
        s = self.settings()['settings']
        self.assertTrue(s['can_save'])
        by = {e['key']: e for e in s['entries']}
        self.assertEqual(by['H3VRPath']['kind'], 'folder')
        self.assertEqual(by['H3VRPath']['value'], 'C:\\Games\\H3VR')
        self.assertEqual(by['Targets']['low'], '1')
        self.assertEqual(by['Enabled']['description'], 'Turns the range on.\nA second line.')
        self.assertEqual(by['Side']['choices'], ['Left', 'Right', 'Both'])
        r = self.settings(changes([(by['Enabled']['ref'], 'true')]))
        self.assertEqual(r['lines'], [T('settings_unchanged')])
        self.assertEqual(TH.rd(self.cfg), SAMPLE.encode())
        r = self.settings(changes([(by['H3VRPath']['ref'], 'D:\\SteamLibrary\\steamapps\\common\\H3VR'),
                                   (by['Targets']['ref'], '7')]))
        self.assertEqual(r['lines'], [T('settings_saved', name='Friendly')])
        self.assertEqual(TH.rd(self.cfg).decode(), SAMPLE.replace('C:\\Games\\H3VR', 'D:\\SteamLibrary\\steamapps\\common\\H3VR')
                         .replace('Targets = 5', 'Targets = 7'))
        self.assertIn('items', r, 'back to the list')
        self.assertFalse([f for f in os.listdir(os.path.dirname(self.cfg)) if f.endswith('.tmp')])

    def test_refusals_say_why_and_write_nothing(self):
        TH.put(self.cfg, SAMPLE.encode())
        by = {e['key']: e for e in self.settings()['settings']['entries']}
        r = self.settings(changes([(by['Targets']['ref'], '99')]), ok=False)
        self.assertEqual(r['lines'], [T('settings_range', setting='Targets', low='1', high='20')])
        r = self.settings('not base64 at all!', ok=False)
        self.assertEqual(r['lines'], [T('settings_bad_request')])
        r = self.settings(changes([(1, 2)]), ok=False)
        self.assertEqual(r['lines'], [T('settings_bad_request')])
        with mock.patch.object(H, 'game_running', lambda: 'RETUBED.exe'):
            s = self.settings()['settings']
            self.assertEqual((s['note'], s['can_save']), (T('settings_running'), False))
            r = self.settings(changes([(by['Targets']['ref'], '6')]), ok=False)
            self.assertEqual(r['lines'], [T('settings_running')])
        self.assertEqual(TH.rd(self.cfg), SAMPLE.encode())

    def test_changes_from_a_file(self):
        TH.put(self.cfg, SAMPLE.encode())
        ref = next(e['ref'] for e in self.settings()['settings']['entries'] if e['key'] == 'Targets')
        f = os.path.join(self.tmp, 'changes.txt')
        TH.put(f, changes([(ref, '3')]).encode())
        self.settings('@' + f)
        self.assertIn(b'Targets = 3\r\n', TH.rd(self.cfg))
        self.assertFalse(os.path.exists(f), 'read once, then deleted')

    def test_only_plugins_have_settings(self):
        self.install(self.put('Patcher.dll', F.patcher()))
        pid = next(r['id'] for r in MM.list_mods(self.data) if r['type'] == 'patcher')
        r = self.run_cmd('mods', 'settings', pid)
        self.assertEqual((r['ok'], r['lines']), (False, [T('settings_not_plugin')]))
        self.assertIsNone(MM.settings_path(self.data, '..\\..\\evil'))
        self.assertIsNone(MM.settings_path(self.data, 'CON'))
        self.assertIsNone(MM.settings_path(self.data, 'a:b'))


class ConsoleTest(TMM.ModmanTest):
    def cfg(self):
        return os.path.join(self.bep, 'config', 'BepInEx.cfg')

    def test_a_new_install_has_the_console_on(self):
        self.on()
        self.assertIs(self.run_cmd('status')['mods']['console'], True)
        self.assertIs(M.state(self.data)['console_once'], True)

    def test_an_older_install_is_turned_on_once_and_the_players_choice_stays(self):
        self.on()
        old = TH.rd(self.cfg()).replace(b'Enabled = true\r\n\r\n## If enabled', b'Enabled = false\r\n\r\n## If enabled')
        old = old.replace(b'## Which log levels', b'## Mine, kept\r\n## Which log levels')
        TH.put(self.cfg(), old)
        doc = M.state(self.data)
        doc.pop('console_once')
        TH.put(os.path.join(self.mods, 'mods.json'), json.dumps(doc).encode())
        self.assertIs(M.console(self.data), False)
        self.assertIs(self.run_cmd('status')['mods']['console'], True, 'the first look turns it on')
        self.assertEqual(TH.rd(self.cfg()), old.replace(b'Enabled = false\r\n\r\n## If enabled',
                                                        b'Enabled = true\r\n\r\n## If enabled'), 'one line changed')
        r = self.run_cmd('mods', 'console', 'off')
        self.assertTrue(r['ok'])
        self.assertIs(r['mods']['console'], False)
        self.assertEqual(TH.rd(self.cfg()), old, 'off again: the file as it was')
        TM.fake_game(self.game)
        said = []
        M.start(self.data, self.game, said.append)
        self.assertIs(M.console(self.data), False, 'never turned on again')
        self.assertIn('console window off', said[-1])
        self.assertIs(self.run_cmd('mods', 'console', 'on')['mods']['console'], True)

    def test_the_start_turns_an_older_install_on(self):
        self.on()
        TH.put(self.cfg(), b'[Logging.Console]\r\nEnabled = false\r\n')
        doc = M.state(self.data)
        doc.pop('console_once')
        TH.put(os.path.join(self.mods, 'mods.json'), json.dumps(doc).encode())
        TM.fake_game(self.game)
        said = []
        args = M.start(self.data, self.game, said.append)
        self.assertEqual(TH.rd(self.cfg()), b'[Logging.Console]\r\nEnabled = true\r\n')
        self.assertTrue(any('console window is on now' in s for s in said), said)
        self.assertNotIn('--enable-console', args)

    def test_a_file_without_the_line_gets_it(self):
        self.on()
        TH.put(self.cfg(), b'[Logging.Disk]\r\nEnabled = true\r\n')
        self.assertIs(M.console(self.data), False, "BepInEx's default")
        self.run_cmd('mods', 'console', 'on')
        self.assertEqual(TH.rd(self.cfg()), b'[Logging.Disk]\r\nEnabled = true\r\n\r\n[Logging.Console]\r\n\r\n'
                                            b'## Enables showing a console for log output.\r\n# Setting type: Boolean\r\n'
                                            b'# Default value: false\r\nEnabled = true\r\n')
        self.assertIs(M.console(self.data), True)

    def test_the_test_switch_opens_no_console_and_changes_no_file(self):
        self.on()
        TM.fake_game(self.game)
        before = TH.rd(self.cfg())
        with mock.patch.dict(os.environ, {M.NO_CONSOLE_ENV: '1'}):
            args = M.start(self.data, self.game)
        self.assertEqual(args[-2:], ['--enable-console', 'false'])
        self.assertEqual(TH.rd(self.cfg()), before)
        os.environ.pop(M.NO_CONSOLE_ENV, None)
        self.assertNotIn('--enable-console', M.start(self.data, self.game))

    def test_without_bepinex_there_is_no_box(self):
        self.assertIsNone(self.run_cmd('status')['mods']['console'])
        self.assertFalse(os.path.exists(self.mods))


if __name__ == '__main__':
    unittest.main()
