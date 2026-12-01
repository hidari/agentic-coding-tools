"""実物の側の契約テスト。registry・OSV・GitHub の releases の実物に、Fake の側と同じ assert を当てる。

外への通信が要るので CI では回さず、手で回す (ファイル名が test_ で始まらないので scripts/run-python-tests.py は
拾わない)。回し方 (cwd はこのディレクトリ):

    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v real_contract

GitHub の API は認証なしで1時間に60回の枠を IP ごとに持つ。GitHubReleases は1回の実行で最大3回 (リリースノートに1〜2回、改名に1回) 使うので、
変異を当てるときは GitHub を叩かない class だけを名指しして回す。
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import registry_contract as rc  # noqa: E402
from adapters.fetcher import UrllibFetcher  # noqa: E402
from tech_briefing.protocols import FetchError  # noqa: E402
from tech_briefing.tools import ERROR_PREFIX  # noqa: E402


class Registries(unittest.TestCase):
    def setUp(self):
        self.box = rc.toolbox(UrllibFetcher())

    def test_registry_metadata(self):
        for eco, pkg in rc.REGISTRY_SAMPLES:
            with self.subTest(eco=eco, pkg=pkg):
                rc.assert_registry_metadata(self, self.box, eco, pkg)

    def test_pypi_accepts_a_name_that_is_not_normalized(self):
        # 大文字と _ を含む名前でも redirect にならずに引ける (fetcher は redirect を追わない)
        for pkg in ("Requests", "python_dateutil"):
            with self.subTest(pkg=pkg):
                rc.assert_registry_metadata(self, self.box, "pypi", pkg)


class Advisories(unittest.TestCase):
    def test_advisory(self):
        box = rc.toolbox(UrllibFetcher())
        for aid in rc.ADVISORY_SAMPLES:
            with self.subTest(aid=aid):
                rc.assert_advisory(self, box, aid)

    def test_unknown_advisory_is_an_error_string_for_the_model(self):
        # 道具の経路では、取得の失敗 (OSV の 404) は例外ではなく誤りの文字列として LLM へ返る
        out = rc.toolbox(UrllibFetcher()).call("advisory", {"id": "CVE-1999-9999999"})
        self.assertTrue(out.startswith(ERROR_PREFIX), out)


class GitHubReleases(unittest.TestCase):
    """認証なしの枠を使う。1回の実行で、リリースノートの取得に1〜2回 (v 付きのタグと素のタグ)、改名したリポジトリに1回使う。"""

    def _core(self):
        # /rate_limit の読み取りは枠を消費しない (2026-12-01、前後の used で確かめた)
        return UrllibFetcher().get_json("https://api.github.com/rate_limit")["resources"]["core"]

    def test_release_notes(self):
        before = self._core()
        rc.assert_release_notes(self, rc.toolbox(UrllibFetcher()), *rc.RELEASE_SAMPLE)
        after = self._core()
        print(f"\nGitHub の認証なしの枠: limit={after['limit']} used {before['used']} -> {after['used']}", file=sys.stderr)
        self.assertLessEqual(after["used"] - before["used"], 2)

    def test_renamed_repository_is_a_refused_redirect(self):
        # 改名したリポジトリの旧い名前は 301 を返し、fetcher は追わない。registry の repository の欄が
        # 旧い名前のままのパッケージは、リリースノートを引けない (限界として受け入れている)
        with self.assertRaises(FetchError) as ctx:
            UrllibFetcher().get_json("https://api.github.com/repos/facebook/react/releases/tags/v19.0.0")
        self.assertEqual(ctx.exception.status, 301)


if __name__ == "__main__":
    unittest.main()
