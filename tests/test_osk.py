"""화면 키보드 설정(osk)을 끈 상태와 켠 상태를 확인한다. 카카오톡·DB·입력 장치를 건드리지 않는다.

실행: python3 -m unittest discover -s tests
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / 'scripts'
OSK_FILES = ('kakao_click.py', 'kakao-click-watch.swift', 'kakao-click-watch.mm')


def load(folder, **env):
    """그 폴더의 kakao-send.py를 새로 불러온다. 앞 시험의 엔진이나 이 컴퓨터의 카톡 설정이 섞이지 않게 한다."""
    clean = {k: v for k, v in os.environ.items() if not k.startswith('KAKAO_')}
    with mock.patch.dict(os.environ, {**clean, **env}, clear=True), mock.patch.object(sys, 'path', list(sys.path)):
        for name in ('kakao_engine', 'kakao_click', 'kakao_db'):
            sys.modules.pop(name, None)
        spec = importlib.util.spec_from_file_location('kakao_send_under_test', Path(folder) / 'kakao-send.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class OskSetting(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.bare = self.tmp / 'scripts'   # 화면 키보드용 파일을 뺀 설치
        shutil.copytree(SCRIPTS, self.bare, ignore=shutil.ignore_patterns(*OSK_FILES, '__pycache__'))
        self.message = self.tmp / 'message.txt'
        self.message.write_text('hello', encoding='utf-8')

    def open_room(self, send, *args, **env):
        """닫힌 방 창을 여는 실행을 화면 스크립트 없이 돌린다. 돌려주는 값: (종료 코드, 낸 줄, 화면 스크립트 호출)."""
        calls = []

        def osa(script, *a, **_):
            calls.append((script, *a))
            if script == 'kakao-open-ui.js':
                return {'ok': True, 'step': 'OPENED'}
            return {'ok': True, 'step': 'CLEAR', 'open': False}

        clean = {k: v for k, v in os.environ.items() if not k.startswith('KAKAO_')}
        with mock.patch.dict(os.environ, {**clean, 'HOME': str(self.tmp), **env}, clear=True), \
                mock.patch.object(send, 'osa', osa), mock.patch.object(send.E, 'target_pid', lambda *_: 1), \
                mock.patch.object(send.E, 'front_pid', lambda: 2):
            code = send.run(['--window', 'room', '--open-only', *args])
        return code, list(send.OUT), calls

    def lower_flag(self, calls):
        return next(c for c in calls if c[:2] == ('kakao-stage-ui.js', 'finish'))[6]

    def test_fresh_install_previews_without_settings_or_osk_files(self):
        env = {'HOME': str(self.tmp / 'home'), 'PATH': os.environ['PATH'], 'PYTHONDONTWRITEBYTECODE': '1'}
        done = subprocess.run([sys.executable, str(self.bare / 'kakao-send.py'), '--chat-id', '1', '--window', 'room', '--file', str(self.message)],
                              env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertTrue(done.stdout.strip().splitlines()[-1].startswith('PREVIEW_ONLY '), done.stdout)

    def test_off_opens_a_room_without_osk_files(self):
        send = load(self.bare)
        self.assertIsNone(send.E.click)
        code, out, calls = self.open_room(send)
        self.assertEqual(code, 0, out)
        self.assertFalse([line for line in out if line.startswith(('RAISE', 'HOLD'))])
        self.assertEqual(self.lower_flag(calls), '1')

    def test_same_moment_click_and_key_waits_only_when_on(self):
        # 보통 키보드를 쓰는 사람도 누름과 키가 같은 때에 찍힐 수 있다. 기록기가 없으면 판단 파일은 이것을 화면 키보드로 짐작한다
        for env, risky in (({}, False), ({'KAKAO_OSK': '1'}, True)):
            with self.subTest(env=env):
                send = load(SCRIPTS, **env)
                with mock.patch.object(send.E.click, 'idle', lambda kind: 100.0), mock.patch.object(send.E.click, 'read_state', dict):
                    self.assertEqual(send.E.click.raise_risk()['why'], 'OSK_CLICK')
                    code, out, calls = self.open_room(send, '--raise-wait', '0', **env)
                self.assertEqual(code, 0, out)
                self.assertEqual(any(line.startswith('RAISE_RISK OSK_CLICK') for line in out), risky)
                self.assertEqual(self.lower_flag(calls), '0' if risky else '1')

    def test_profile_setting_wins_over_environment(self):
        profiles = self.tmp / 'profiles.json'
        profiles.write_text(json.dumps({'on': {'osk': True}, 'off': {'osk': False}, 'unset': {}}), encoding='utf-8')
        for env, want in (({}, (True, False, False)), ({'KAKAO_OSK': '1'}, (True, False, True))):
            with self.subTest(env=env):
                send = load(SCRIPTS, **env)
                with mock.patch.dict(os.environ, {'KAKAO_PROFILES': str(profiles)}):
                    self.assertEqual(tuple(send.E.load_profile(n).osk for n in ('on', 'off', 'unset')), want)

    def test_on_without_the_file_stops_before_touching_kakao(self):
        send = load(self.bare, KAKAO_OSK='1')
        code, out, calls = self.open_room(send, KAKAO_OSK='1')
        self.assertEqual((code, calls), (1, []))
        self.assertTrue(out[-1].startswith('FAIL OSK_FILE_MISSING'), out)


    def put_back(self, send, press, key=None, osk=False):
        """가려서 숨긴 에이전트 전용 계정을 뒤로 되돌리는 일을 가짜 시계로 돌린다. 돌려주는 값: (끝 단계, 화면 스크립트 호출)."""
        profiles = self.tmp / 'profiles.json'
        profiles.write_text(json.dumps({'agent': {'agent_only': True, 'osk': osk, 'state_dir': str(self.tmp / 'state')}}), encoding='utf-8')
        now, calls = [1000.0], []

        def sleep(sec):
            now[0] += sec

        def osa(*a, **_):
            calls.append(a)
            return {'ok': True, 'step': 'RESTED'}

        clock = types.SimpleNamespace(time=lambda: now[0], monotonic=lambda: now[0], sleep=sleep)
        since = {1: lambda: press and now[0] - press, 10: lambda: key and now[0] - key}
        with mock.patch.dict(os.environ, {'KAKAO_PROFILES': str(profiles)}):
            prof = send.E.load_profile('agent')
        send.E.use_osk(prof)
        with mock.patch.object(send.E, 'time', clock), mock.patch.object(send.E, 'osa', osa), \
                mock.patch.object(send.E, 'target_pid', lambda *_: 1), mock.patch.object(send.E, '_since', lambda kind: since[kind]()), \
                mock.patch.object(send.E, 'pressed_window', lambda ago: 77):
            if send.E.click is None:
                return send.E.rest_loop(prof, 10.0), calls
            with mock.patch.object(send.E.click, 'idle', lambda kind: since[kind]()), mock.patch.object(send.E.click, 'read_state', dict):
                return send.E.rest_loop(prof, 10.0), calls

    def test_off_puts_a_hidden_app_back_without_osk_files(self):
        self.assertEqual(self.put_back(load(self.bare), press=990.0), ('RESTED', [('kakao-stage-ui.js', 'rest', '77')]))

    def test_same_moment_click_and_key_keeps_the_app_hidden_only_when_on(self):
        for osk, want in ((False, 'RESTED'), (True, 'REST_TIMEOUT')):
            with self.subTest(osk=osk):
                step, calls = self.put_back(load(SCRIPTS), press=990.0, key=990.0, osk=osk)
                self.assertEqual((step, bool(calls)), (want, not osk))

    def test_unreadable_press_keeps_the_app_hidden(self):
        self.assertEqual(self.put_back(load(self.bare), press=None), ('REST_TIMEOUT', []))

    def test_put_back_command_starts_without_osk_files(self):
        profiles = self.tmp / 'profiles.json'
        profiles.write_text(json.dumps({'agent': {'agent_only': True, 'bundle_id': 'test.kakao.not-installed', 'state_dir': str(self.tmp / 'state')}}), encoding='utf-8')
        env = {'HOME': str(self.tmp), 'PATH': os.environ['PATH'], 'PYTHONDONTWRITEBYTECODE': '1', 'KAKAO_PROFILES': str(profiles)}
        (self.tmp / 'state').mkdir()
        done = subprocess.run([sys.executable, str(self.bare / 'kakao_engine.py'), '--rest', 'agent'],
                              env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.strip()), (1, 'APP_NOT_RUNNING'), done.stderr)


if __name__ == '__main__':
    unittest.main()
