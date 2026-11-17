"""레포 전체 금지 패턴 검사 (SH-006). 테스트를 돌릴 때마다 자동으로 확인한다.

걸리면 메시지에 파일:줄이 나온다. 값·원본 행은 출력하지 않는다.
"""
import re
import subprocess
import sys
import unittest
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
THIS = Path(__file__).resolve()

RAW_ROW_OUTPUT = re.compile(r"\.head\(|print\((row|rows|line)\b")
EXTENSION_PKGS = re.compile(r"^\s*(import|from)\s+(pandas|numpy|matplotlib|pydantic|requests|PIL)\b", re.M)
DJANGO_IMPORT = re.compile(r"^\s*(import|from)\s+django\b", re.M)
# 화면 파일이 외부 주소에서 무언가를 불러오는 형태만 잡는다(주석 속 주소는 통과)
EXTERNAL_LOAD = re.compile(
    r"""(src|href)\s*=\s*["']?(https?:)?//|url\(\s*["']?(https?:)?//|@import|fetch\(\s*["']https?:""", re.I
)
FORBIDDEN_TRACKED = re.compile(r"\.xlsx$|(^|/)\.env$|center_private/|backend/data/raw/", re.I)


def _hits(paths, pattern):
    """pattern에 걸린 '파일:줄' 목록."""
    hits = []
    for path in paths:
        if path.resolve() == THIS:
            continue
        for no, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{path.relative_to(ROOT)}:{no}")
    return hits


class RepoRulesTest(unittest.TestCase):
    def test_no_raw_row_output(self):
        self.assertEqual(_hits(BACKEND.rglob("*.py"), RAW_ROW_OUTPUT), [], "원본 행 출력 코드(head·print(row))")

    def test_no_extension_module_packages(self):
        self.assertEqual(_hits(BACKEND.rglob("*.py"), EXTENSION_PKGS), [], "확장 모듈 패키지 import")

    def test_no_django_outside_web(self):
        paths = [p for d in ("engine", "agent", "cards") for p in (BACKEND / d).rglob("*.py")]
        self.assertEqual(_hits(paths, DJANGO_IMPORT), [], "engine·agent·cards의 Django import")

    def test_no_external_urls_in_frontend(self):
        paths = [p for p in (ROOT / "frontend").rglob("*") if p.suffix in (".html", ".js", ".css")]
        self.assertEqual(_hits(paths, EXTERNAL_LOAD), [], "화면 파일의 외부 주소(CDN) 불러오기")

    def test_requirements_pinned_and_pure_python(self):
        lines = [l.strip() for l in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()]
        reqs = [l for l in lines if l and not l.startswith("#")]
        self.assertTrue(reqs)
        for req in reqs:
            self.assertRegex(req, r"^[A-Za-z0-9_.-]+==[0-9][^\s]*$", "버전 고정(==)")
            name, version = req.split("==")
            if sys.prefix == sys.base_prefix:
                continue  # 가상환경 밖: PC 전체 패키지는 이 프로젝트 것이 아니므로 버전 고정만 본다
            try:
                dist = metadata.distribution(name)
            except metadata.PackageNotFoundError:
                self.fail(f"{name}가 가상환경에 없음: pip install -r requirements.txt")
            self.assertEqual(dist.version, version, f"{name} 설치 버전이 requirements와 다름")
            wheel = dist.read_text("WHEEL") or ""
            self.assertIn("none-any", wheel, f"{name}가 순수 Python(py3-none-any)이 아님")

    def test_no_forbidden_files_tracked(self):
        try:
            out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("git 레포가 아님(예: 제출 ZIP)")
        self.assertEqual([f for f in out.splitlines() if FORBIDDEN_TRACKED.search(f)], [], "올리면 안 되는 파일")


class RepoRulesSelfCheck(unittest.TestCase):
    """검사 규칙이 실제로 걸러 내는지 확인(규칙이 조용히 무력해지는 것 방지)."""

    def test_patterns_catch_examples(self):
        self.assertTrue(RAW_ROW_OUTPUT.search("df.head()"))
        self.assertTrue(RAW_ROW_OUTPUT.search("print(row)"))
        self.assertTrue(EXTENSION_PKGS.search("import pandas as pd"))
        self.assertTrue(DJANGO_IMPORT.search("from django.conf import settings"))
        self.assertTrue(EXTERNAL_LOAD.search('<script src="https://cdn.example.com/x.js">'))
        self.assertTrue(EXTERNAL_LOAD.search("src=//cdn.example.com/x.js"))
        self.assertTrue(EXTERNAL_LOAD.search("background: url(https://x/y.png)"))
        self.assertFalse(EXTERNAL_LOAD.search(" * Bootstrap v5.3.3 (https://getbootstrap.com/)"))
        self.assertTrue(FORBIDDEN_TRACKED.search("docs/데이터목록.xlsx"))
        self.assertTrue(FORBIDDEN_TRACKED.search(".env"))
        self.assertFalse(FORBIDDEN_TRACKED.search(".env.example"))


if __name__ == "__main__":
    unittest.main()
