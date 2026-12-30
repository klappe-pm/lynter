#!/usr/bin/env python3
"""Check that every place a project writes its version agrees, and that a release tag matches.

Run it as: python3 -I version_check.py [--config release-kit.json] [--root .] [--tag=TAG]
Exit 0: everything agrees. Exit 1: something disagrees. Exit 2: something could not be checked.
It reads files and asks git questions. It never writes, tags, pushes or uses the network.
"""

from __future__ import annotations

import sys


def python_is_supported(version: tuple[int, ...]) -> bool:
    """Say so, in one plain line, when this Python has no TOML reader."""
    if tuple(version[:2]) >= (3, 11):
        return True
    sys.stderr.write("release-kit needs Python 3.11 or later\n")
    return False


if not python_is_supported(tuple(sys.version_info[:3])):
    raise SystemExit(2)

import argparse  # noqa: E402
import ast  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import stat  # noqa: E402
import subprocess  # noqa: E402
import tomllib  # noqa: E402
import warnings  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any, NoReturn  # noqa: E402

DEFAULT_CONFIG = "release-kit.json"
MAX_BYTES = 5_000_000
CONFIG_FIELDS = {"source", "places", "tagPrefix", "mainBranch", "changelog", "workflow"}
PLACE_FIELDS = {
    "python": {"type", "path"},
    "json": {"type", "path", "key"},
    "toml": {"type", "path", "key"},
    "regex": {"type", "path", "pattern"},
}
VERSION = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+_-]*")
COMMIT = re.compile(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}")


class CannotCheck(Exception):
    """The check could not be made. The text is written for the person who ran it."""


@dataclass(frozen=True)
class Problem:
    kind: str  # "mismatch" or "cannot check"
    text: str


@dataclass
class Result:
    version: str | None = None
    checked: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        kinds = {problem.kind for problem in self.problems}
        return 2 if "cannot check" in kinds else 1 if kinds else 0


def one_line(text: str) -> str:
    """Printable ASCII only, so no text from a file or a tag can start a new output line.

    Used once, where a line is printed. Text in a result or an exception is not escaped yet.
    """
    return re.sub(r"[^ -~]", lambda match: json.dumps(match[0])[1:-1], text)


# Reading files


def read_bytes(root: Path, path: str) -> bytes:
    """The bytes of a regular file that really is inside the root, links followed first."""
    if not isinstance(path, str):
        raise CannotCheck("a file path must be text, relative to the project root")
    parts = path.split("/")
    if not path or "\\" in path or "\0" in path or path.startswith("/") or ".." in parts:
        raise CannotCheck(f"{json.dumps(path)}: must be a relative path inside the project")
    try:
        base = root.resolve(strict=True)
        real = (base / path).resolve(strict=True)
        if not real.is_relative_to(base):
            raise CannotCheck(f"{path}: leads outside the project")
        info = real.stat()
        if not stat.S_ISREG(info.st_mode):
            raise CannotCheck(f"{path}: is not a regular file")
        if info.st_size > MAX_BYTES:
            raise CannotCheck(f"{path}: is larger than {MAX_BYTES} bytes")
        return real.read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        raise CannotCheck(f"{path}: file not found") from None
    except (OSError, RuntimeError, ValueError) as error:
        reason = getattr(error, "strerror", None) or "the path cannot be followed"
        raise CannotCheck(f"{path}: cannot be read ({reason})") from None


def read_text(root: Path, path: str) -> str:
    """Strict UTF-8, without a leading byte order mark, and with CRLF read as LF."""
    try:
        text = read_bytes(root, path).decode("utf-8")
    except UnicodeDecodeError as error:
        raise CannotCheck(f"{path}: is not UTF-8 (byte {error.start})") from None
    return text.removeprefix("\ufeff").replace("\r\n", "\n")


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for key, value in pairs:
        if key in found:
            raise ValueError(f"the key {json.dumps(key)} appears twice")
        found[key] = value
    return found


def _no_constant(name: str) -> NoReturn:
    raise ValueError(f"{name} is not a JSON value")


def read_json(root: Path, path: str) -> dict[str, Any]:
    text = read_text(root, path)
    try:
        data = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except (ValueError, RecursionError) as error:
        raise CannotCheck(f"{path}: is not valid JSON ({error})") from None
    if not isinstance(data, dict):
        raise CannotCheck(f"{path}: must hold one JSON object")
    return data


def read_toml(root: Path, path: str) -> dict[str, Any]:
    text = read_text(root, path)
    try:
        return tomllib.loads(text)
    except (ValueError, RecursionError) as error:
        raise CannotCheck(f"{path}: is not valid TOML ({error})") from None


# Reading one version place


def describe(place: dict[str, Any]) -> str:
    """The file and the key or pattern, as every message names them."""
    path = place["path"]
    if place["type"] == "python":
        return f"{path} __version__"
    if place["type"] == "regex":
        return f"{path} pattern {json.dumps(place['pattern'])}"
    key = place["key"]
    plain = all(re.fullmatch(r"[A-Za-z0-9_-]+", part) for part in key)
    return f"{path} {'.'.join(key) if plain else json.dumps(key)}"


def _binds_version(node: ast.AST) -> bool:
    if isinstance(node, ast.Name):
        return node.id == "__version__" and not isinstance(node.ctx, ast.Load)
    if isinstance(node, ast.alias):
        return (node.asname or node.name) == "__version__"
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name == "__version__"
    return False


def _read_python(root: Path, place: dict[str, Any]) -> list[tuple[str, int | None]]:
    where = describe(place)
    text = read_text(root, place["path"])
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        running = f"Python {sys.version_info[0]}.{sys.version_info[1]}"
        raise CannotCheck(f"{where}: {running} cannot parse the file") from None
    lines = [getattr(node, "lineno", 0) for node in ast.walk(tree) if _binds_version(node)]
    if not lines:
        raise CannotCheck(f"{where}: is not assigned in the file")
    if len(lines) > 1:
        listed = ", ".join(str(line) for line in sorted(lines))
        raise CannotCheck(f"{where}: is assigned more than once (lines {listed})")
    for node in tree.body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if any(map(_binds_version, targets)):
            value = node.value
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                if not value.value:
                    raise CannotCheck(f"{where}: is empty")
                return [(value.value, node.lineno)]
    raise CannotCheck(f"{where}: line {lines[0]} is not a plain top level string assignment")


def _read_key(root: Path, place: dict[str, Any]) -> list[tuple[str, int | None]]:
    where = describe(place)
    toml = place["type"] == "toml"
    data = read_toml(root, place["path"]) if toml else read_json(root, place["path"])
    value: Any = data
    for part in place["key"]:
        if not isinstance(value, dict) or part not in value:
            project = data.get("project")
            dynamic = project.get("dynamic") if isinstance(project, dict) else None
            listed = isinstance(dynamic, list) and "version" in dynamic
            if toml and place["key"] == ["project", "version"] and listed:
                raise CannotCheck(
                    f"{where}: is listed under project.dynamic, so the build fills it in; "
                    "name the file the build reads it from"
                )
            raise CannotCheck(f"{where}: key not found")
        value = value[part]
    if isinstance(value, str):
        if not value:
            raise CannotCheck(f"{where}: is empty")
        return [(value, None)]
    if isinstance(value, dict):
        kind = "a table" if toml else "an object"
        hint = ""
        if toml and place["key"][-1] == "version":
            hint = "; for a workspace version, name workspace.package.version in the root file"
        raise CannotCheck(f"{where}: is {kind}, not a string{hint}")
    kinds = {type(None): "null", bool: "a boolean", int: "a number", float: "a number"}
    kind = "a list" if isinstance(value, list) else kinds.get(type(value), "a date or time")
    raise CannotCheck(f"{where}: is {kind}, not a string")


def _read_regex(root: Path, place: dict[str, Any]) -> list[tuple[str, int | None]]:
    where = describe(place)
    text = read_text(root, place["path"])
    found: list[tuple[str, int | None]] = []
    for match in re.finditer(place["pattern"], text, re.MULTILINE):
        line = text.count("\n", 0, match.start()) + 1
        if not match[1]:
            raise CannotCheck(f"{where}: the capture on line {line} is empty")
        found.append((match[1], text.count("\n", 0, match.start(1)) + 1))
    if not found:
        raise CannotCheck(f"{where}: matched nothing")
    return found


def read_place(root: Path, place: dict[str, Any]) -> list[tuple[str, int | None]]:
    """Every version text at this place, with its line when the reader knows it."""
    _check_place(place, "the place")
    readers = {"python": _read_python, "regex": _read_regex}
    return readers.get(place["type"], _read_key)(root, place)


# Reading the config


def _check_place(place: Any, name: str) -> None:
    if not isinstance(place, dict):
        raise CannotCheck(f"{name} must be one object with a type and a path")
    kind = place.get("type")
    if not isinstance(kind, str) or kind not in PLACE_FIELDS:
        raise CannotCheck(f"{name}: type must be one of {', '.join(sorted(PLACE_FIELDS))}")
    wrong = sorted(set(place) ^ PLACE_FIELDS[kind])
    if wrong:
        state = "is not a field" if wrong[0] in place else "is missing"
        raise CannotCheck(f"{name}: {json.dumps(wrong[0])} {state} for type {kind}")
    if not isinstance(place["path"], str) or not place["path"]:
        raise CannotCheck(f"{name}: path must be a file path")
    if "key" in place:
        key = place["key"]
        if not isinstance(key, list) or not key or not all(isinstance(k, str) for k in key):
            raise CannotCheck(
                f'{name}: key must be a list of names, such as ["package", "version"]'
            )
    if "pattern" in place:
        pattern = place["pattern"]
        if not isinstance(pattern, str):
            raise CannotCheck(f"{name}: pattern must be text")
        try:
            groups = re.compile(pattern, re.MULTILINE).groups
        except (re.error, ValueError, OverflowError, RecursionError) as error:
            raise CannotCheck(f"{name}: pattern is not valid ({error})") from None
        if groups != 1:
            raise CannotCheck(f"{name}: pattern must have exactly one capture, this has {groups}")


def _check_config(config: dict[str, Any]) -> None:
    refuse_unknown(config, CONFIG_FIELDS, "the config")
    if "source" not in config:
        raise CannotCheck("the config has no source")
    _check_place(config["source"], "source")
    places = config.get("places", [])
    if not isinstance(places, list):
        raise CannotCheck("places must be a list")
    for index, place in enumerate(places, start=1):
        _check_place(place, f"place {index}")
    rules = {
        "tagPrefix": (r"[A-Za-z0-9._/-]{0,40}", "a short plain prefix, or empty text for none"),
        "mainBranch": (r"(?!-)(?!.*\.\.)[A-Za-z0-9._/-]+", "a branch name, such as main"),
        "changelog": (r"(?s).+", "a file path"),
    }
    for name, (pattern, meaning) in rules.items():
        value = config.get(name, "x")
        if not isinstance(value, str) or not re.fullmatch(pattern, value):
            raise CannotCheck(f"{name} must be {meaning}")


def refuse_unknown(data: dict[str, Any], known: set[str], name: str) -> None:
    unknown = sorted(set(data) - known)
    if unknown:
        raise CannotCheck(f"{name} has an unknown field {json.dumps(unknown[0])}")


def load_config(root: Path, path: str = DEFAULT_CONFIG) -> dict[str, Any]:
    config = read_json(root, path)
    try:
        _check_config(config)
    except CannotCheck as error:
        raise CannotCheck(f"{path}: {error}") from None
    return config


# The checks that need a tag

# A list marker with text after it. With five or more spaces, only the first belongs to the marker.
LIST_ITEM = re.compile(r"( {0,3}(?:[-*+]|[0-9]{1,9}[.)]))(?:( {1,4})(?=[^ ])| (?= *[^ ]))")


def has_changelog_heading(text: str, version: str) -> bool:
    """A level 2 heading whose first word is the version, outside code blocks and comments."""
    name = re.escape(version)
    heading = re.compile(rf" {{0,3}}##[ \t]+(?:\[v?{name}\]|v?{name})(?:[ \t(]|$)")
    items: list[int] = []  # how far the text of each open list item is indented
    block = ""  # the fence of the open code block, or "<!--" inside a comment
    for line in text.split("\n"):
        line = line.expandtabs(4)
        if line.strip():
            # A line that is indented less ends a list item, and any block that began inside it.
            while items and len(line) - len(line.lstrip(" ")) < items[-1]:
                items.pop()
                block = ""
        rest = line[items[-1] :] if items else line
        while not block and (item := LIST_ITEM.match(rest)):
            width = len(item[1]) + len(item[2] or " ")
            items.append((items[-1] if items else 0) + width)
            rest = rest[width:]
        # A comment block, as Markdown reads one: it hides whole lines, up to the one that ends it.
        if block == "<!--" or (not block and re.match(r" {0,3}<!--", rest)):
            block = "" if "-->" in line else "<!--"
            continue
        mark = re.match(r" {0,3}(`{3,}|~{3,})(.*)$", rest)
        if block:
            if mark and mark[1].startswith(block) and not mark[2].strip():
                block = ""
        elif mark and not (mark[1][0] == "`" and "`" in mark[2]):
            block = mark[1]
        elif heading.match(line):
            return True
    return False


def _git(root: Path, *args: str) -> tuple[int, str, str]:
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1", LC_ALL="C")
    command = ["git", "--no-replace-objects", "-C", str(root), *args]
    try:
        # A fixed program and an argument list: no shell ever sees a tag or a branch name.
        done = subprocess.run(  # noqa: S603
            command, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False
        )
    except subprocess.TimeoutExpired:
        raise CannotCheck("branch: git did not answer within 30 seconds") from None
    except OSError:
        raise CannotCheck("branch: git could not be started; is it installed?") from None
    out, err = (raw.decode("utf-8", "replace").strip() for raw in (done.stdout, done.stderr))
    return done.returncode, out, err


def _has_ref(root: Path, name: str) -> bool:
    """Whether exactly this ref exists. rev-parse would also accept refs/tags/ plus the name."""
    code, _, err = _git(root, "show-ref", "--verify", "--quiet", name)
    if code not in (0, 1):
        raise CannotCheck(f"branch: git could not look for {name} ({err})")
    return code == 0


def _check_branch(
    root: Path, branch: str, commit: str | None, agreed_tag: str | None, result: Result
) -> None:
    """Add what agrees and what does not to the result. Raises CannotCheck when git cannot say."""
    code, out, err = _git(root, "rev-parse", "--is-inside-work-tree")
    if code != 0 or out != "true":
        raise CannotCheck(f"branch: this is not a git work tree ({err or 'no work tree'})")
    # A shallow clone can answer "not an ancestor" for a commit that is on the branch.
    code, out, err = _git(root, "rev-parse", "--is-shallow-repository")
    if code != 0 or out != "false":
        raise CannotCheck(
            "branch: the clone is shallow; fetch full history, such as fetch-depth: 0"
        )
    ref = f"refs/remotes/origin/{branch}"
    if not _has_ref(root, ref):
        raise CannotCheck(f"branch: {ref} is not in this clone; fetch it first")
    code, tip, err = _git(root, "rev-parse", "--verify", f"{ref}^{{commit}}")
    if code != 0:
        raise CannotCheck(f"branch: {ref} does not lead to a commit ({err})")
    code, head, err = _git(root, "rev-parse", "--verify", "HEAD^{commit}")
    if code != 0:
        raise CannotCheck(f"branch: HEAD does not lead to a commit ({err})")
    if commit is not None:
        code, found, err = _git(root, "rev-parse", "--verify", f"{commit}^{{commit}}")
        if code != 0:
            raise CannotCheck(f"branch: commit {commit} is not in this clone ({err})")
        # The versions were read from the checked out files, so they say nothing about another one.
        if found != head:
            raise CannotCheck(
                f"branch: the files here are from commit {head}, not {found}; check that one out"
            )
    if agreed_tag is not None and _has_ref(root, f"refs/tags/{agreed_tag}"):
        name = f"refs/tags/{agreed_tag}"
        code, tagged, err = _git(root, "rev-parse", "--verify", f"{name}^{{commit}}")
        if code != 0:
            raise CannotCheck(f"branch: {name} does not lead to a commit ({err})")
        if tagged != head:
            text = f"tag {json.dumps(agreed_tag)}: is on commit {tagged}, not {head}"
            result.problems.append(Problem("mismatch", text))
    code, _, err = _git(root, "merge-base", "--is-ancestor", head, tip)
    if code == 0:
        result.checked.append(f"commit {head} is on origin/{branch}")
    elif code == 1:
        text = f"branch: commit {head} is not on origin/{branch}"
        result.problems.append(Problem("mismatch", text))
    else:
        raise CannotCheck(f"branch: git could not compare the commit with origin/{branch} ({err})")


def check_version(
    root: Path, config: dict[str, Any], *, tag: str | None = None, commit: str | None = None
) -> Result:
    """Run every check and collect every problem. Raises CannotCheck only for bad arguments."""
    _check_config(config)
    places = config.get("places", [])
    branch = config.get("mainBranch")
    changelog = config.get("changelog")
    if tag is None and not places:
        raise CannotCheck("nothing to compare: the config lists no places and no tag was given")
    if tag is not None and not tag:
        raise CannotCheck("--tag is empty")
    if tag is not None and "tagPrefix" not in config:
        raise CannotCheck('--tag needs tagPrefix in the config; use "" when tags have no prefix')
    if commit is not None and (tag is None or branch is None):
        raise CannotCheck("--commit is only used with --tag and with mainBranch in the config")
    if commit is not None and not COMMIT.fullmatch(commit):
        raise CannotCheck("--commit must be a full commit id of 40 or 64 characters")

    result = Result()

    def fail(kind: str, error: Exception | str) -> None:
        result.problems.append(Problem(kind, str(error)))

    source = describe(config["source"])
    try:
        found = read_place(root, config["source"])
        if len(found) > 1:
            lines = ", ".join(str(line) for _, line in found)
            raise CannotCheck(f"{source}: the source must match once, not on lines {lines}")
        if not VERSION.fullmatch(found[0][0]):
            raise CannotCheck(f"{source}: {json.dumps(found[0][0])} is not a version")
        result.version = found[0][0]
        result.checked.append(f"{source} is {json.dumps(result.version)} (the source)")
    except CannotCheck as error:
        fail("cannot check", error)
    version = result.version

    for place in places:
        where = describe(place)
        try:
            values = read_place(root, place)
        except CannotCheck as error:
            fail("cannot check", error)
            continue
        if version is None:
            result.skipped.append(f"{where} (no source version to compare with)")
            continue
        wrong = [(value, line) for value, line in values if value != version]
        for value, line in wrong:
            at = f"{where} line {line}" if line else where
            expected = f"expected {json.dumps(version)} (from {source})"
            fail("mismatch", f"{at}: found {json.dumps(value)}, {expected}")
        if not wrong:
            result.checked.append(f"{where} is {json.dumps(version)}")

    if tag is None:
        if changelog is not None:
            result.skipped.append("changelog (no --tag)")
        if branch is not None:
            result.skipped.append("branch (no --tag)")
        return result

    agreed_tag = None
    if version is None:
        result.skipped.append("tag (no source version to compare with)")
    elif tag == config["tagPrefix"] + version:
        agreed_tag = tag
        result.checked.append(f"tag is {json.dumps(tag)}")
    else:
        wanted = json.dumps(config["tagPrefix"] + version)
        fail("mismatch", f"tag: found {json.dumps(tag)}, expected {wanted} (from {source})")

    if changelog is not None and version is None:
        result.skipped.append("changelog (no source version to compare with)")
    elif changelog is not None and version is not None:
        try:
            if has_changelog_heading(read_text(root, changelog), version):
                result.checked.append(f"{changelog} has a heading for {version}")
            else:
                fail("mismatch", f"{changelog}: no level 2 heading for {version}")
        except CannotCheck as error:
            fail("cannot check", error)

    if branch is not None:
        try:
            _check_branch(root, branch, commit, agreed_tag, result)
        except CannotCheck as error:
            fail("cannot check", error)
    return result


# The command


class Parser(argparse.ArgumentParser):
    """An argument parser whose errors go through the same one line output as all others."""

    def error(self, message: str) -> NoReturn:
        raise CannotCheck(message)


def root_folder(text: str) -> Path:
    """The --root option. Path("") is the current folder, so an unset variable is refused."""
    if not text:
        raise CannotCheck("--root is empty")
    return Path(text)


def main(argv: list[str] | None = None) -> int:
    parser = Parser(prog="version_check.py", description=__doc__, allow_abbrev=False)
    parser.formatter_class = argparse.RawDescriptionHelpFormatter
    parser.add_argument("--config", default=DEFAULT_CONFIG, help="config file, from the root")
    parser.add_argument(
        "--root", type=root_folder, default=".", help="the project folder (default: .)"
    )
    parser.add_argument("--tag", help="also check this tag; write it as --tag=TAG")
    parser.add_argument("--commit", help="the tagged commit; it must be checked out")
    try:
        args = parser.parse_args(argv)
        config = load_config(args.root, args.config)
        result = check_version(args.root, config, tag=args.tag, commit=args.commit)
    except CannotCheck as error:
        print(one_line(f"cannot check: {error}"), file=sys.stderr)
        return 2
    for line in result.checked:
        print(one_line(f"ok: {line}"))
    for line in result.skipped:
        print(one_line(f"skipped: {line}"))
    sys.stdout.flush()  # so a log shows what agrees first, then what does not
    for problem in result.problems:
        print(one_line(f"{problem.kind}: {problem.text}"), file=sys.stderr)
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
