"""떠 있는 카톡 앱의 PID 찾기를 확인한다. 카카오톡을 건드리지 않는다.

실행: python3 -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / 'scripts'
with mock.patch.object(sys, 'path', [str(SCRIPTS), *sys.path]):
    import kakao_engine as engine


class AppPid(unittest.TestCase):
    def test_reads_pid_with_and_without_quotes(self):
        for info in ('"pid"=385\n', 'pid = 385\n'):   # 앞의 것이 macOS 12.7.6의 출력
            answers = {'find': 'ASN:0x0-0xd00d-"카카오톡":\n', 'front': 'ASN:0x0-0xd00d:\n', 'info': info}
            with self.subTest(info=info), mock.patch.object(engine, '_lsappinfo', lambda *args: answers[args[0]]):
                self.assertEqual(engine.app_pids(engine.DEFAULT_BUNDLE), [385])
                self.assertEqual(engine.front_pid(), 385)


if __name__ == '__main__':
    unittest.main()
