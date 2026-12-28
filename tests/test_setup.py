"""처음 설정(setup)과 방 목록·검색·읽기를 가짜 카톡 자료로 확인한다. 진짜 카카오톡·DB·설정 파일을 건드리지 않는다.

실행: python3 -m unittest discover -s tests   (sqlcipher3도 Homebrew sqlcipher도 없으면 DB를 여는 시험은 건너뛴다)
"""
import ctypes
import hashlib
import json
import os
import plistlib
import shutil
import stat
import subprocess
import sys
import sysconfig
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / 'scripts'
with mock.patch.object(sys, 'path', [str(SCRIPTS), *sys.path]):
    import kakao_account
    import kakao_db

UUID = 'AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE'
ME = 12345
DAY = 1_700_000_000   # 2023-11-15 07:13:20 KST
BIG = 18400000000000001   # 2^53보다 큰 방 번호


def setUpModule():
    # 계정을 찾는 하위 프로세스가 kakao_account를 불러올 수 있게 이 파일의 시험 동안만 경로를 넣는다(다른 시험은 자기 사본을 불러온다)
    path = mock.patch.object(sys, 'path', [str(SCRIPTS), *sys.path])
    path.start()
    unittest.addModuleCleanup(path.stop)


def account_key(user_id):
    return 'DESIGNATEDFRIENDSREVISION:' + hashlib.sha512(str(user_id).encode()).hexdigest()


class Derivation(unittest.TestCase):
    def test_known_values(self):
        # kakaocli 0.6.0 `auth --verbose`에 같은 가짜 UUID와 user ID를 넣어 나온 값(열쇠는 앞 16자만 보여 준다)
        self.assertTrue(kakao_account.secure_key(UUID, ME).startswith('09370703034c75bc'))
        self.assertEqual(kakao_account.database_name(UUID, ME), '41d955f9bda54b4af4c5ef87c2954421e0fc1efb939c01b77077b29dd8d55364706a0e98db7259')

    def test_finds_the_account_that_made_the_file(self):
        hashes = [hashlib.sha512(str(n).encode()).digest() for n in (777, ME)]   # 예전에 로그인했던 계정 해시가 남아 있다
        with mock.patch.object(kakao_account, 'CHUNK', 5000):
            find = lambda limit: kakao_account.find_user_id(UUID, '/x/' + kakao_account.database_name(UUID, ME), hashes, limit)
            self.assertEqual(find(20000), ME)
            self.assertEqual(find(10000), 0)


class FakeKakao(unittest.TestCase):
    """HOME을 임시 폴더로 바꾸고 그 안에 카톡 자료 폴더 모양을 만든다."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        clean = {k: v for k, v in os.environ.items() if not k.startswith('KAKAO_') or k == 'KAKAO_SQLCIPHER_LIB'}
        env = mock.patch.dict(os.environ, {**clean, 'HOME': str(self.home)}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        library = Path(os.path.expanduser(kakao_account.LIBRARY))
        self.folder = library / 'Application Support' / 'com.kakao.KakaoTalkMac'
        self.prefs = library / 'Preferences'
        self.env_file = self.home / '.config' / 'kakaocli-skill' / 'secrets.env'

    def login(self):
        self.folder.mkdir(parents=True)
        self.prefs.mkdir()
        keys = {account_key(0): 0, account_key(ME): 7, 'other': 1}
        (self.prefs / 'com.kakao.KakaoTalkMac.0A1B.plist').write_bytes(plistlib.dumps(keys, fmt=plistlib.FMT_BINARY))
        self.db = self.folder / kakao_account.database_name(UUID, ME)

    def test_missing_folder_says_what_to_do(self):
        with self.assertRaisesRegex(RuntimeError, '로그인'):
            kakao_account.db_files()

    def test_no_permission_points_to_full_disk_access(self):
        with mock.patch.object(os, 'listdir', side_effect=PermissionError), self.assertRaisesRegex(RuntimeError, '전체 디스크 접근'):
            kakao_account.db_files()

    def test_newest_db_comes_first(self):
        self.login()
        old, now = self.folder / ('a' * 78), self.folder / ('b' * 78)
        for f, at in ((old, 200), (now, 100), (Path(f'{now}-wal'), 300), (self.folder / 'cache', 900)):
            f.write_bytes(b'')
            os.utime(f, (at, at))
        self.assertEqual(kakao_account.db_files(), [str(now), str(old)])

    def test_empty_account_is_skipped(self):
        self.login()
        self.assertEqual(kakao_account.account_hashes(), [hashlib.sha512(str(ME).encode()).digest()])

    def test_env_file_keeps_other_lines_and_is_private(self):
        path = self.home / 'mine.env'
        path.write_text('OTHER=1\nexport KAKAO_USER_ID=9\nKAKAO_DB_KEY=old\n', encoding='utf-8')
        kakao_db.write_env(str(path), {'KAKAO_DB_KEY': 'new', 'KAKAO_USER_ID': ME})
        self.assertEqual(path.read_text(encoding='utf-8'), f'OTHER=1\nKAKAO_DB_KEY="new"\nKAKAO_USER_ID="{ME}"\n')
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        with mock.patch.dict(os.environ, {'KAKAO_ENV_FILE': str(path)}):
            self.assertEqual(kakao_db.env_val('KAKAO_DB_KEY'), 'new')

    def make_db(self):
        """빈 가짜 카톡 DB를 진짜와 같은 방법(호환 3)으로 암호화해 만든다."""
        try:
            lib = kakao_db._sqlcipher()
        except RuntimeError as e:
            self.skipTest(str(e))
        members = plistlib.dumps([2, 3], fmt=plistlib.FMT_BINARY).hex()
        sql = f"""
            PRAGMA cipher_default_compatibility = 3; PRAGMA KEY='{kakao_account.secure_key(UUID, ME)}';
            CREATE TABLE NTChatContext (userId INTEGER);
            CREATE TABLE NTUser (userId INTEGER, linkId INTEGER, nickName TEXT, friendNickName TEXT, displayName TEXT);
            CREATE TABLE NTOpenLink (linkId INTEGER, linkName TEXT);
            CREATE TABLE NTChatRoom (chatId INTEGER, type INTEGER, linkId INTEGER, chatName TEXT, lastUpdatedAt INTEGER, activeMembersCount INTEGER,
                                     countOfNewMessage INTEGER, displayMemberIds BLOB, directChatMemberUserId INTEGER);
            CREATE TABLE NTChatMessage (chatId INTEGER, logId INTEGER, authorId INTEGER, type INTEGER, message TEXT, sentAt INTEGER);
            INSERT INTO NTChatContext VALUES ({ME});
            INSERT INTO NTUser VALUES ({ME},0,'나야','',''), (2,0,'둘','저장한 둘',''), (3,0,'셋','',''), (2,50,'오픈 둘','','');
            INSERT INTO NTOpenLink VALUES (50,'열린 방'), (51,'내 프로필');
            INSERT INTO NTChatRoom VALUES ({BIG},0,0,'',{DAY + 50},2,0,NULL,2), (2,1,0,'',{DAY + 40},3,4,X'{members}',0), (3,4,50,'',{DAY + 30},9,0,NULL,0),
                                          (4,5,0,'',{DAY + 20},1,0,NULL,0), (5,3,51,'',{DAY + 10},2,0,X'{plistlib.dumps([3], fmt=plistlib.FMT_BINARY).hex()}',0);
            INSERT INTO NTChatMessage VALUES ({BIG},10,2,1,'100% 맞아',{DAY}), ({BIG},11,{ME},1,'1000개',{DAY + 5}), ({BIG},12,2,2,NULL,{DAY + 6}),
                                             ({BIG},{kakao_db.SENDING},{ME},1,'보내는 중 100%',{DAY + 7}), (3,13,2,1,'it''s 100%',{DAY + 8});
        """
        h = ctypes.c_void_p()
        self.assertEqual(lib.sqlite3_open_v2(str(self.db).encode(), ctypes.byref(h), 0x6, None), 0)
        self.assertEqual(lib.sqlite3_exec(h, sql.encode(), None, None, None), 0, kakao_db._errmsg(lib, h))
        lib.sqlite3_close(h)

    def run_cmd(self, *args):
        out, err = [], []
        with mock.patch.object(sys, 'argv', ['kakao_db.py', *args]), mock.patch.object(kakao_account, 'device_uuid', lambda: UUID), \
                mock.patch.object(kakao_account, 'CHUNK', 10000), \
                mock.patch('builtins.print', lambda *a, file=None, **_: (err if file else out).append(' '.join(map(str, a)))):
            code = kakao_db.main()
        return code, '\n'.join(out), '\n'.join(err)

    def test_setup_then_read(self):
        self.login()
        self.make_db()
        code, _, err = self.run_cmd('rooms')
        self.assertEqual(code, 1)
        self.assertIn('setup', err)

        code, out, err = self.run_cmd('setup', '--max', '20000')
        self.assertEqual(code, 0, err)
        saved = self.env_file.read_text(encoding='utf-8')
        key = kakao_account.secure_key(UUID, ME)
        self.assertEqual(saved, f'KAKAO_DB_KEY="{key}"\nKAKAO_DB_PATH="{self.db}"\nKAKAO_USER_ID="{ME}"\n')
        for secret in (key, str(ME), UUID, self.db.name):
            self.assertNotIn(secret, out + err)

        with mock.patch.object(kakao_account, 'find_user_id', side_effect=AssertionError('다시 찾지 않는다')):
            self.assertEqual(self.run_cmd('setup')[0], 0)
        self.assertEqual(self.run_cmd('status')[0], 0)

        rooms = json.loads(self.run_cmd('rooms', '--json')[1])
        self.assertEqual([(r['chat_id'], r['kind'], r['name']) for r in rooms],
                         [(str(BIG), '1:1', '저장한 둘'), ('2', '단톡', '저장한 둘, 셋'), ('3', '오픈채팅', '열린 방'), ('4', '나', '나야'), ('5', '오픈 1:1', '셋')])

        hits = json.loads(self.run_cmd('search', '100%', '--json')[1])
        self.assertEqual([(m['log_id'], m['name']) for m in hits], [('10', '둘'), ('13', '오픈 둘')])
        self.assertEqual(json.loads(self.run_cmd('search', "it's", '--room', '열린 방', '--json')[1])[0]['log_id'], '13')

        code, out, _ = self.run_cmd('read', '1:1 아닌 이름')
        self.assertEqual(code, 1)
        code, out, _ = self.run_cmd('read', '열린')
        self.assertEqual((code, out), (0, "2023-11-15 07:13  오픈 둘: it's 100%"))
        code, out, _ = self.run_cmd('read', str(BIG), '--since', '2023-11-15 07:13:25')
        self.assertEqual(out, '2023-11-15 07:13  나: 1000개\n2023-11-15 07:13  둘: [사진]')
        self.assertEqual(json.loads(self.run_cmd('SELECT count(*) FROM NTChatRoom')[1]), [[5]])

    def test_setup_without_the_account_leaves_no_file(self):
        self.login()
        self.make_db()
        code, _, err = self.run_cmd('setup', '--max', '10000')
        self.assertEqual(code, 1)
        self.assertIn('--max 20000', err)
        self.assertFalse(self.env_file.exists())


class Library(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        package = Path(tmp.name) / 'sqlcipher3'
        package.mkdir()
        (package / '__init__.py').write_text("raise AssertionError('묶음을 불러오지 않는다')", encoding='utf-8')
        self.extension = package / ('_sqlite3' + sysconfig.get_config_var('EXT_SUFFIX'))
        self.extension.write_bytes(b'not a library')
        (package / '_sqlite3.cpython-00-darwin.so').write_bytes(b'')   # 다른 파이썬 판의 파일
        for patch in (mock.patch.object(sys, 'path', [tmp.name, *sys.path]), mock.patch.object(kakao_db, '_lib', None),
                      mock.patch.dict(os.environ, {'KAKAO_SQLCIPHER_LIB': ''})):
            patch.start()
            self.addCleanup(patch.stop)

    def test_package_comes_before_homebrew(self):
        self.assertEqual(kakao_db._libraries()[0], str(self.extension))
        with mock.patch.dict(os.environ, {'KAKAO_SQLCIPHER_LIB': __file__}):
            self.assertEqual(kakao_db._libraries()[:2], [__file__, str(self.extension)])

    def test_unusable_package_falls_through_then_says_how_to_install(self):
        with mock.patch.object(kakao_db, '_libraries', lambda: ['bad', 'good']), \
                mock.patch.object(ctypes, 'CDLL', side_effect=[OSError('다른 칩'), mock.MagicMock(name='good')]) as load:
            kakao_db._sqlcipher()
        self.assertEqual([c.args[0] for c in load.call_args_list], ['bad', 'good'])
        kakao_db._lib = None
        with mock.patch.object(kakao_db, '_libraries', lambda: [str(self.extension)]), \
                self.assertRaisesRegex(RuntimeError, '/usr/bin/python3 -m pip install --user sqlcipher3==0.7.0'):
            kakao_db._sqlcipher()


class NoOutsideTools(unittest.TestCase):
    def test_runs_with_only_system_path(self):
        with tempfile.TemporaryDirectory() as home:
            bare = Path(home) / 'scripts'   # 스크립트만 복사한 설치
            shutil.copytree(SCRIPTS, bare, ignore=shutil.ignore_patterns('__pycache__'))
            done = subprocess.run([sys.executable, str(bare / 'kakao_db.py'), 'status'], capture_output=True, text=True, timeout=60,
                                  env={'HOME': home, 'PATH': '/usr/bin:/bin', 'PYTHONDONTWRITEBYTECODE': '1'})
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn('설정 파일: 없음', done.stdout)
        self.assertEqual(done.stderr, '')


if __name__ == '__main__':
    unittest.main()
