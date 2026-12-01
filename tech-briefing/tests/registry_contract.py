"""registry・advisory・GitHub の releases の取得先と交わす契約の assert。

Fake の側 (test_fakes_contract.py) と実物の側 (real_contract.py) が同じ assert を当てる。どちらも
ToolBox.call の本番の経路を通し、値 (最新の版など) ではなく形を見る。FAKE_RESPONSES は実物の応答
(2026-12-01に real_contract.py の取得先から取ったもの) の形を、契約が読む欄に縮めた写し。
"""

import json
import re
import tempfile
from pathlib import Path

from tech_briefing.config import Config
from tech_briefing.tools import ERROR_PREFIX, ToolBox

# 実物で引く公開のパッケージと advisory。誰でも知っている名前だけを置く
# 標本ごとに見るもの (2026-12-01の実物): @types/node は scoped の名前の %2F、debug は repository の git://、
# flask は project_urls の末尾の /、attrs は github という鍵、sqlalchemy は全部の版を含む大きい JSON (約6MB)
REGISTRY_SAMPLES = (
    ("npm", "react"),
    ("npm", "@types/node"),
    ("npm", "debug"),
    ("crates", "serde"),
    ("pypi", "requests"),
    ("pypi", "flask"),
    ("pypi", "attrs"),
    ("pypi", "sqlalchemy"),
)
ADVISORY_SAMPLES = ("CVE-2021-44228", "GHSA-jfh8-c2jp-5v3q", "RUSTSEC-2021-0124")
# リリースノートは registry が示す配布元から引く。GitHub の認証なしの枠を使うので1件だけにする
RELEASE_SAMPLE = ("crates", "serde")

_REPO = re.compile(r"https://github\.com/[^/]+/[^/]+")
# 結果の上限は契約の対象ではないので、切り詰めが起きない大きさにする
_LIMIT = 1_000_000

FAKE_RESPONSES = {
    "https://registry.npmjs.org/react/latest": {
        "name": "react",
        "version": "19.3.1",
        "repository": {"url": "git+https://github.com/react/react.git", "type": "git", "directory": "packages/react"},
    },
    "https://registry.npmjs.org/@types%2Fnode/latest": {
        "name": "@types/node",
        "version": "26.6.11",
        "repository": {"url": "https://github.com/DefinitelyTyped/DefinitelyTyped.git", "type": "git", "directory": "types/node"},
    },
    "https://registry.npmjs.org/debug/latest": {
        "name": "debug",
        "version": "4.4.3",
        "repository": {"url": "git://github.com/debug-js/debug.git", "type": "git"},
    },
    "https://crates.io/api/v1/crates/serde": {
        "crate": {"max_stable_version": "1.0.229", "max_version": "1.0.229", "repository": "https://github.com/serde-rs/serde"}
    },
    "https://pypi.org/pypi/requests/json": {
        "info": {
            "version": "2.34.2",
            "project_urls": {"Documentation": "https://requests.readthedocs.io", "Source": "https://github.com/psf/requests"},
        }
    },
    "https://pypi.org/pypi/flask/json": {
        "info": {
            "version": "3.1.2",
            "project_urls": {"Documentation": "https://flask.palletsprojects.com/", "Source": "https://github.com/pallets/flask/"},
        }
    },
    "https://pypi.org/pypi/attrs/json": {
        "info": {
            "version": "25.4.0",
            "project_urls": {"Funding": "https://github.com/sponsors/hynek", "GitHub": "https://github.com/python-attrs/attrs"},
        }
    },
    "https://pypi.org/pypi/sqlalchemy/json": {
        "info": {
            "version": "2.1.9",
            "project_urls": {
                "Documentation": "https://docs.sqlalchemy.org",
                "Homepage": "https://www.sqlalchemy.org",
                "Source Code": "https://github.com/sqlalchemy/sqlalchemy",
            },
        }
    },
    "https://api.osv.dev/v1/vulns/CVE-2021-44228": {
        "id": "CVE-2021-44228",
        "aliases": ["GHSA-jfh8-c2jp-5v3q"],
        "affected": [{"package": {"ecosystem": "Maven", "name": "org.apache.logging.log4j:log4j-core"}, "ranges": []}],
        "references": [{"type": "ADVISORY", "url": "https://nvd.nist.gov/vuln/detail/CVE-2021-44228"}],
    },
    "https://api.osv.dev/v1/vulns/GHSA-jfh8-c2jp-5v3q": {
        "id": "GHSA-jfh8-c2jp-5v3q",
        "aliases": ["CVE-2021-44228"],
        "affected": [{"package": {"ecosystem": "Maven", "name": "org.apache.logging.log4j:log4j-core"}, "ranges": []}],
        "references": [{"type": "ADVISORY", "url": "https://github.com/advisories/GHSA-jfh8-c2jp-5v3q"}],
    },
    "https://api.osv.dev/v1/vulns/RUSTSEC-2021-0124": {
        "id": "RUSTSEC-2021-0124",
        "aliases": ["CVE-2021-45710", "GHSA-fg7r-2g4j-5cgr"],
        "affected": [{"package": {"ecosystem": "crates.io", "name": "tokio"}, "ranges": []}],
        "references": [{"type": "PACKAGE", "url": "https://crates.io/crates/tokio"}],
    },
    "https://api.github.com/repos/serde-rs/serde/releases/tags/v1.0.229": {
        "tag_name": "v1.0.229",
        "name": "v1.0.229",
        "published_at": "2026-11-01T00:00:00Z",
        "body": "- 変更点",
    },
}


def toolbox(fetcher) -> ToolBox:
    config = Config("契約テスト", ("docs.example.org",), (), None, ("npm", "crates", "pypi"))
    return ToolBox(Path(tempfile.gettempdir()), config, fetcher, _LIMIT)


def _ok(tc, out: str) -> dict:
    tc.assertFalse(out.startswith(ERROR_PREFIX), out)
    return json.loads(out)


def assert_registry_metadata(tc, box: ToolBox, ecosystem: str, package: str) -> dict:
    out = _ok(tc, box.call("registry_metadata", {"ecosystem": ecosystem, "package": package}))
    tc.assertEqual(set(out), {"ecosystem", "package", "latest_version", "repository"})
    tc.assertIsInstance(out["latest_version"], str)
    tc.assertIsInstance(out["repository"], str)
    tc.assertIsNotNone(_REPO.fullmatch(out["repository"]), out["repository"])
    return out


def assert_advisory(tc, box: ToolBox, advisory_id: str) -> dict:
    out = _ok(tc, box.call("advisory", {"id": advisory_id}))
    # 標本の ID はどれも OSV で自分の記録として引けるので、id の一致だけでは aliases の欄を見ない。
    # 標本はどれも別の ID の alias を持つので、aliases が空でないことも契約に入れる
    tc.assertIn(advisory_id, [out["id"], *(out["aliases"] or [])])
    tc.assertIsInstance(out["aliases"], list)
    tc.assertGreater(len(out["aliases"]), 0)
    tc.assertIsInstance(out["affected"], list)
    tc.assertGreater(len(out["affected"]), 0)
    tc.assertIsInstance(out["references"], list)
    return out


def assert_release_notes(tc, box: ToolBox, ecosystem: str, package: str) -> dict:
    latest = assert_registry_metadata(tc, box, ecosystem, package)["latest_version"]
    out = _ok(tc, box.call("release_notes", {"ecosystem": ecosystem, "package": package, "version": latest}))
    tc.assertIn(out["tag"], (f"v{latest}", latest))
    tc.assertIsInstance(out["body"], str)
    return out
