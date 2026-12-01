"""呼び出し側のリポジトリの中のパスの正規形と、中身を LLM へ送るファイルの読み取り。

設定の検査 (criteria・files・issues_glob) と道具の path の検査が同じ正規形の規則を使い、criteria の読み取りと
道具の読み取りが同じ「symlink を辿らない」読み手を使う。規則が2か所に分かれると、片方だけが NUL や
symlink を通すずれが生まれるため。エラーの文面は呼び出し側 (設定の誤りか、LLM へ返す道具の誤りか) が決める。
"""

import fnmatch
import os
import stat
from pathlib import Path

# canonical_parts が拒否した理由。呼び出し側はこの値から自分の文面を選ぶ
UNREPRESENTABLE = "unrepresentable"
OUTSIDE = "outside"
NON_CANONICAL = "non-canonical"
GIT = "git"
# glob_shape が glob にだけ足す理由
RECURSIVE = "recursive"
UNCLOSED_CLASS = "unclosed-class"


class PathShapeError(ValueError):
    """正規形の相対パスではない。reason は上の定数のどれか。"""

    def __init__(self, reason: str, value: str):
        super().__init__(f"{reason}: {value!r}")
        self.reason = reason


class UnreadableFile(ValueError):
    """symlink を含む経路・通常のファイルでないもの・開けないファイル。"""


def is_git_name(name: str) -> bool:
    """パスの1つの component が .git か。"""
    # 大小を区別しない FS (macOS の既定) では .GIT も .git と同じ実体を指すので、casefold して比べる
    return name.casefold() == ".git"


def canonical_parts(value: str) -> tuple[str, ...]:
    """リポジトリの root からの正規形の相対パス (glob を含んでよい) を component に分けて返す。"""
    # NUL と孤立したサロゲートは OS のパスへ変換できず、開く時点で ValueError になる。形の誤りとして先に拒否する
    if "\x00" in value:
        raise PathShapeError(UNREPRESENTABLE, value)
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise PathShapeError(UNREPRESENTABLE, value) from None
    parts = value.split("/")
    if value.startswith("/") or ".." in parts:
        raise PathShapeError(OUTSIDE, value)
    # glob は正規形の相対パスに当てるので、. や空の segment を含む値は照合と実体がずれ、検索が黙って0件になる
    if any(p in ("", ".") for p in parts):
        raise PathShapeError(NON_CANONICAL, value)
    # .git/config には checkout の認証情報が残りうる (未確認) ので、名前で拒否する
    if any(is_git_name(p) for p in parts):
        raise PathShapeError(GIT, value)
    return tuple(parts)


def _unclosed_class(part: str) -> bool:
    """segment の中に、閉じない [ があるか。読み方は fnmatch.translate に揃える。"""
    # translate は [ と [! の直後の ] をクラスの中身として読む。閉じた位置の次から先を読み続ける
    i = 0
    while i < len(part):
        if part[i] != "[":
            i += 1
            continue
        j = i + 1
        if part[j:j + 1] == "!":
            j += 1
        if part[j:j + 1] == "]":
            j += 1
        j = part.find("]", j)
        if j < 0:
            return True
        i = j + 1
    return False


def glob_shape(glob: str) -> tuple[str, ...]:
    """files と issues_glob の glob を canonical_parts の規則に加えて検査し、component に分けて返す。

    照合 (glob_match) は segment ごとなので、segment をまたぐ書き方を拒否する。** は segment の中では * と同じになり、
    書いた人が意図した任意の深さには当たらない。閉じない [ は文字クラスの中に / を書いた形で、区切りで割れて別の意味になる。
    名前の [ は [[] と書く。素の [ は設定の誤りになる。
    """
    parts = canonical_parts(glob)
    for part in parts:
        if "**" in part:
            raise PathShapeError(RECURSIVE, glob)
        if _unclosed_class(part):
            raise PathShapeError(UNCLOSED_CLASS, glob)
    return parts


def _segments_match(rel: str, glob: str) -> bool:
    rel_parts = rel.split("/")
    glob_parts = glob.split("/")
    return len(rel_parts) == len(glob_parts) and all(
        fnmatch.fnmatchcase(r, g) for r, g in zip(rel_parts, glob_parts)
    )


def glob_match(rel: str, glob: str) -> bool:
    """正規形の相対パス rel が glob に当たるか。

    fnmatch をパス全体に当てると * が / をまたぎ、docs/* が docs の下のすべての深さに当たる。設定の files は
    LLM が読めるファイルの境界なので、書いた段より深いファイルへ黙って広がらないよう、segment ごとにも当てる。
    パス全体の fnmatch との積にするので、glob_shape に抜けがあっても当たる範囲は fnmatch を超えない。
    glob_shape を通った glob では segment ごとの照合だけでも fnmatch を超えないことを
    tests/test_tools.py の GlobMatchOnlyNarrows が縛る。
    """
    return fnmatch.fnmatchcase(rel, glob) and _segments_match(rel, glob)


def read_regular(root: Path, rel: str, errors: str = "strict") -> str:
    """root からの相対パス rel を canonical_parts の規則で検査し、component を1つずつ lstat して、
    symlink を含む経路と通常のファイル以外を拒否して UTF-8 で読む。

    正規形でない rel は PathShapeError、読めないものは UnreadableFile (どちらも ValueError)。
    errors は str.decode の errors と同じ。
    """
    # 呼び出し元 (criteria・read_file・検索) が別々に検査すると、迂回した経路だけが .git を読める。
    # 規則は読み手の中で1回だけ通す
    parts = canonical_parts(rel)
    # macOS の一時ディレクトリのように root 自体が symlink の下にあることがあるので、root は先に解決し、
    # symlink の検査は root より下の component だけに行う
    base = Path(root).resolve()
    current = base
    try:
        for part in parts:
            current = current / part
            if stat.S_ISLNK(os.lstat(current).st_mode):
                raise UnreadableFile(f"symlink は辿りません: {rel}")
        if not stat.S_ISREG(os.lstat(current).st_mode):
            raise UnreadableFile(f"通常のファイルではありません: {rel}")
        if not current.resolve().is_relative_to(base):
            raise UnreadableFile(f"リポジトリの外です: {rel}")
        # 検査と open のあいだに差し替えられても最後の component の symlink は辿らない
        fd = os.open(current, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with open(fd, encoding="utf-8", errors=errors) as f:
            return f.read()
    except OSError as e:
        raise UnreadableFile(f"読めません: {rel} ({e.strerror})") from None
