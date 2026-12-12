#!/usr/bin/env python3
"""Check that quoted source citations in an answer are real.

A citation looks like  <ref>:<line>: "quote"  where <ref> is a short name such as
[MAN]/01_Overview.md or a plain file path. Short names are defined in the answer as
"- [NAME]: path", and an optional "Paths are relative to <dir>" line gives the base.

Usage:
  check_citations.py FILE            answer saved in a file
  check_citations.py -               answer from stdin
  check_citations.py --last          last assistant answer of this project's Claude Code session
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

STATUSES = ("OK", "LINE-SHIFT", "NOT-FOUND", "FILE-MISSING", "AMBIGUOUS", "UNQUOTED", "IMAGE", "NO-SOURCE")
FAILING = {"NOT-FOUND", "FILE-MISSING"}
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".svg", ".gif")

BASE_RE = re.compile(r"paths?\s+(?:are\s+)?relative\s+to\s+`?([^`\s]+?)`?(?:[.:)]*\s*$|[.:)]*\s|`)", re.I)
NAME_DEF_RE = re.compile(r"^\s*[-*]\s*\[([A-Za-z0-9_.-]+)\]:\s+(.+?)\s*$")
NO_SOURCE_RE = re.compile(r"no source (?:was )?found|không tìm thấy nguồn|không có nguồn", re.I)
QUOTE_RE = re.compile(r"\"([^\"]+)\"|“([^”]+)”")
# anchor  :<line>  or  :<line>-<line>  (hyphen or en dash), followed by end, ':' or space or backtick
ANCHOR_RE = re.compile(r":(\d+)(?:\s*[-–]\s*(\d+))?(?=$|[:\s`,;)])")
SHORT_REF_RE = re.compile(r"\[([A-Za-z0-9_.-]+)\]")
FILE_TOKEN_RE = re.compile(r"[\w./~$-]+\.[A-Za-z0-9]{1,5}$")


@dataclass
class Citation:
    ref: str
    line: int | None
    line_end: int | None
    quotes: list[str]
    is_image: bool
    raw: str
    quote_before: str | None = None  # inline style: "quote" (ref:line)


@dataclass
class Answer:
    base: str | None
    names: dict[str, str]
    citations: list[Citation] = field(default_factory=list)
    no_source: int = 0


@dataclass
class Result:
    status: str
    citation: Citation
    path: Path | None
    found_line: int | None
    note: str = ""
    quote: str = ""


# ---------------------------------------------------------------- normalization

def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("|", " ").replace("`", "").replace("**", "").replace("*", "")
    text = re.sub(r"\s+", " ", text).strip()
    return text.casefold()


def split_segments(quote: str) -> list[str]:
    parts = re.split(r"\.\.\.|…", quote)
    return [normalize(p) for p in parts if normalize(p)]


def segments_in(segments: list[str], haystack: str) -> bool:
    pos = 0
    for seg in segments:
        i = haystack.find(seg, pos)
        if i < 0:
            return False
        pos = i + len(seg)
    return True


# ---------------------------------------------------------------- parsing

def _strip_ticks(s: str) -> str:
    s = s.strip()
    if s.startswith("`") and "`" in s[1:]:
        return s[1:s.index("`", 1)]
    return s


def _parse_name_value(value: str) -> str:
    value = value.strip()
    if value.startswith("`"):
        return _strip_ticks(value)
    m = re.match(r"^(.*?)\s*\([^()]*\)\s*$", value)
    if m and (m.group(1).endswith("/") or re.search(r"\.[A-Za-z0-9]{1,5}$", m.group(1))):
        return m.group(1)
    return value


def _find_ref_start(line: str, end: int) -> int | None:
    """Return start index of the ref that ends at `end` (exclusive)."""
    prefix = line[:end]
    # short name ref: last "[NAME]" whose following text up to end has no quote/backtick
    starts = [m.start() for m in SHORT_REF_RE.finditer(prefix)]
    for s in reversed(starts):
        between = prefix[s:]
        if '"' in between or "“" in between:
            continue
        return s
    # backticked path: `path:12`
    tick = prefix.rfind("`")
    if tick >= 0 and FILE_TOKEN_RE.search(prefix[tick + 1:]):
        return tick + 1
    m = re.search(r"[^\s`\"(]+$", prefix)
    if m and FILE_TOKEN_RE.search(m.group(0)):
        return m.start()
    return None


def _quotes_after(text: str) -> list[str]:
    return [a or b for a, b in QUOTE_RE.findall(text)]


def _quote_spans(line: str) -> list[tuple[int, int]]:
    return [m.span() for m in QUOTE_RE.finditer(line)]


def _parse_citation_line(line: str) -> list[Citation]:
    cits: list[Citation] = []
    spans = _quote_spans(line)
    anchors = [m for m in ANCHOR_RE.finditer(line) if not any(a <= m.start() < b for a, b in spans)]
    used_until = 0
    for idx, m in enumerate(anchors):
        if m.start() < used_until:
            continue
        start = _find_ref_start(line, m.start())
        if start is None:
            continue
        ref = line[start:m.start()].strip().strip("`")
        if not ref or ref.lower().endswith(IMAGE_EXT):
            continue
        nxt = anchors[idx + 1].start() if idx + 1 < len(anchors) else len(line)
        tail = line[m.end():nxt]
        before = None
        if line[:start].rstrip().endswith("("):
            prev = _quotes_after(line[used_until:start])
            before = prev[-1] if prev else None
        cits.append(Citation(ref=ref, line=int(m.group(1)),
                             line_end=int(m.group(2)) if m.group(2) else None,
                             quotes=_quotes_after(tail), is_image=False, raw=line.strip(),
                             quote_before=before))
        used_until = m.end()
    if cits:
        return cits
    # image refs (no line number)
    for im in re.finditer(r"(\[[A-Za-z0-9_.-]+\][^\s,`\"]*|[^\s,`\"(]+)\.(png|jpe?g|svg|gif)\b", line, re.I):
        ref = im.group(0)
        if SHORT_REF_RE.match(ref) or "/" in ref:
            cits.append(Citation(ref=ref, line=None, line_end=None, quotes=_quotes_after(line[im.end():]),
                                 is_image=True, raw=line.strip()))
    return cits


def parse_answer(text: str) -> Answer:
    ans = Answer(base=None, names={})
    for line in text.splitlines():
        if ans.base is None:
            bm = BASE_RE.search(line)
            if bm:
                ans.base = bm.group(1)
                continue
        nm = NAME_DEF_RE.match(line)
        if nm and not ANCHOR_RE.search(nm.group(2).split("`")[0] if nm.group(2).startswith("`") else nm.group(2)):
            ans.names[nm.group(1)] = _parse_name_value(nm.group(2))
            continue
        if NO_SOURCE_RE.search(line):
            ans.no_source += 1
            continue
        ans.citations.extend(_parse_citation_line(line))
    return ans


# ---------------------------------------------------------------- resolution

class UnresolvedVariable(Exception):
    pass


SECRET_NAME_RE = re.compile(r"PASS|SECRET|TOKEN|KEY|PW|CRED|AUTH", re.I)
PATH_NAME_RE = re.compile(r"_(ROOT|DIR|PATH|HOME)$")
ALLOWED_VARS: set[str] = set()  # extra names from --allow-var / CHECK_CITATIONS_VARS


def _env_file_allowed(name: str) -> bool:
    if SECRET_NAME_RE.search(name):
        return False
    return name in ALLOWED_VARS or bool(PATH_NAME_RE.search(name))


def _read_var_from_env_file(name: str, env_file: Path | None) -> str:
    if env_file is None or not env_file.is_file():
        return ""
    try:
        out = subprocess.run(["bash", "-c", f'source "$1" >/dev/null 2>&1; printf %s "${{{name}}}"', "_", str(env_file)],
                             capture_output=True, text=True, timeout=10)
        return out.stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def expand_vars(path: str, env_file: Path | None) -> str:
    def repl(m: re.Match) -> str:
        name = m.group(1) or m.group(2)
        if SECRET_NAME_RE.search(name) and name not in ALLOWED_VARS:
            raise UnresolvedVariable(f"${name} looks like a secret and is not read from the env file")
        val = os.environ.get(name)
        if not val and env_file is not None:
            if not _env_file_allowed(name):
                raise UnresolvedVariable(f"${name} is not set and is not read from the env file "
                                         f"(use --allow-var {name})")
            val = _read_var_from_env_file(name, env_file)
        if not val:
            raise UnresolvedVariable(f"variable ${name} is not set")
        return val
    path = re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)", repl, path)
    return os.path.expanduser(path)


def _expand_names(ref: str, names: dict[str, str], depth: int = 0) -> str:
    if depth > 10:
        return ref
    m = SHORT_REF_RE.match(ref)
    if not m or m.group(1) not in names:
        return ref
    value = names[m.group(1)]
    rest = ref[m.end():]
    if rest and not rest.startswith("/") and not value.endswith("/"):
        rest = "/" + rest
    if value.endswith("/") and rest.startswith("/"):
        rest = rest[1:]
    return _expand_names(value + rest, names, depth + 1)


def _glob_one(path: Path) -> list[Path]:
    s = str(path)
    if "..." in s or "…" in s:
        pattern = glob.escape(s.replace("…", "\0").replace("...", "\0")).replace("\0", "*")
        return sorted(Path(p) for p in glob.glob(pattern))
    return [path] if path.exists() else []


def resolve_ref(ref: str, names: dict[str, str], base: Path | None, cwd: Path,
                env_file: Path | None = None) -> list[Path]:
    is_short = bool(SHORT_REF_RE.match(ref))
    expanded = expand_vars(_expand_names(ref, names), env_file)
    p = Path(expanded)
    if p.is_absolute():
        return _glob_one(p)
    roots = [base, cwd] if is_short else [cwd, base]
    for root in roots:
        if root is None:
            continue
        found = _glob_one(Path(root) / p)
        if found:
            return found
    if not is_short and len(p.parts) == 1:
        return _find_by_name(cwd, p.name)
    return []


SKIP_DIRS = {"node_modules", "_build", "build", "__pycache__", "venv"}


def _find_by_name(root: Path, name: str, max_depth: int = 6) -> list[Path]:
    """Workspace refs written as a bare file name: find the file under root."""
    hits: list[Path] = []
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root):
        depth = len(Path(dirpath).relative_to(root).parts)
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS and depth < max_depth]
        if name in filenames:
            hits.append(Path(dirpath) / name)
    return sorted(hits)


# ---------------------------------------------------------------- checking

def _norm_lines(path: Path) -> list[str]:
    return [normalize(l) for l in path.read_text(encoding="utf-8", errors="replace").splitlines()]


def _find_quote(lines: list[str], segments: list[str], lo: int, hi: int) -> int | None:
    """1-based line where the quote starts, searching windows that begin in [lo, hi]."""
    lo = max(lo, 1)
    hi = min(hi, len(lines))
    for span in (1, 2, 3):
        for start in range(lo, hi + 1):
            chunk = " ".join(lines[start - 1:start - 1 + span])
            if segments_in(segments, chunk):
                return start
    return None


def check_quote(c: Citation, quote: str, path: Path, window: int) -> Result:
    segs = split_segments(quote)
    if not segs:
        return Result("UNQUOTED", c, path, None, "empty quote", quote)
    lines = _norm_lines(path)
    lo = c.line - window
    hi = (c.line_end or c.line) + window
    joined = " ".join(lines[max(lo, 1) - 1:min(hi, len(lines))])
    if segments_in(segs, joined):
        found = _find_quote(lines, segs, lo, hi) or c.line
        return Result("OK", c, path, found, "", quote)
    found = _find_quote(lines, segs, 1, len(lines))
    if found:
        return Result("LINE-SHIFT", c, path, found, "", quote)
    return Result("NOT-FOUND", c, path, None, "", quote)


def check_citation(c: Citation, names: dict[str, str], base: Path | None, cwd: Path,
                   window: int = 3, env_file: Path | None = None) -> Result:
    return check_citation_all(c, names, base, cwd, window, env_file)[0]


def check_citation_all(c: Citation, names, base, cwd, window: int = 3, env_file: Path | None = None) -> list[Result]:
    try:
        paths = resolve_ref(c.ref, names, base, cwd, env_file)
    except UnresolvedVariable as e:
        return [Result("FILE-MISSING", c, None, None, str(e))]
    except (OSError, ValueError):
        return [Result("FILE-MISSING", c, None, None, "cannot resolve the path")]
    if not paths:
        return [Result("FILE-MISSING", c, None, None, "no such file")]
    if len(paths) > 1:
        return [Result("AMBIGUOUS", c, None, None, f"{len(paths)} files match")]
    path = paths[0]
    try:
        if not path.is_file():
            return [Result("FILE-MISSING", c, None, None, "not a file")]
        if c.is_image:
            return [Result("IMAGE", c, path, None, "file exists, content not checked")]
        return _check_text(c, path, window)
    except (OSError, ValueError):
        return [Result("FILE-MISSING", c, None, None, "cannot read the file")]


def _check_text(c: Citation, path: Path, window: int) -> list[Result]:
    n_lines = len(path.read_text(encoding="utf-8", errors="replace").splitlines())
    if c.line is not None and not 1 <= c.line <= n_lines:
        return [Result("NOT-FOUND", c, path, None, f"line {c.line} out of range (file has {n_lines} lines)")]
    after = [check_quote(c, q, path, window) for q in c.quotes]
    if c.quote_before and (not after or all(r.status == "NOT-FOUND" for r in after)):
        before = check_quote(c, c.quote_before, path, window)
        if before.status != "NOT-FOUND" or not after:
            return [before]
    if not after:
        return [Result("UNQUOTED", c, path, None, "line exists, content not checked")]
    return after


# ---------------------------------------------------------------- transcript (--last)

def project_dir_for(cwd: Path, projects_root: Path) -> Path:
    return projects_root / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))


def _is_real_user_prompt(rec: dict) -> bool:
    if rec.get("type") != "user" or rec.get("isSidechain") or rec.get("isMeta"):
        return False
    content = (rec.get("message") or {}).get("content")
    if isinstance(content, str):
        return True
    if isinstance(content, list):
        return any(b.get("type") == "text" for b in content if isinstance(b, dict)) and \
            not any(b.get("type") == "tool_result" for b in content if isinstance(b, dict))
    return False


def last_assistant_text(jsonl: Path) -> tuple[str, Path | None]:
    texts: list[str] = []
    cwd: Path | None = None
    with jsonl.open(encoding="utf-8") as fh:
        for raw in fh:
            raw = raw.strip()
            if not raw:
                continue
            rec = json.loads(raw)
            if _is_real_user_prompt(rec):
                texts = []
                continue
            if rec.get("type") != "assistant" or rec.get("isSidechain"):
                continue
            if rec.get("cwd"):
                cwd = Path(rec["cwd"])
            for block in (rec.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "text" and block.get("text", "").strip():
                    texts.append(block["text"])
    return "\n".join(texts), cwd


# ---------------------------------------------------------------- CLI

def _fmt(r: Result) -> str:
    c = r.citation
    loc = f"{c.ref}" if c.line is None else f"{c.ref}:{c.line}" + (f"-{c.line_end}" if c.line_end else "")
    if r.status == "LINE-SHIFT":
        loc += f" -> {r.found_line}"
    q = f'  "{r.quote[:60]}"' if r.quote else ""
    note = f"  ({r.note})" if r.note else ""
    return f"{r.status:<13}{loc}{q}{note}"


def _default_env_file() -> Path | None:
    v = os.environ.get("CHECK_CITATIONS_ENV_FILE")
    if v:
        return Path(v).expanduser()
    p = Path("~/.env.bash").expanduser()
    return p if p.is_file() else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="answer file, or - for stdin")
    ap.add_argument("--last", action="store_true", help="read the last assistant answer from the session transcript")
    ap.add_argument("--transcript", type=Path, help="transcript JSONL to use with --last")
    ap.add_argument("--base", type=Path, help="override the base directory")
    ap.add_argument("--cwd", type=Path, help="directory for workspace file refs")
    ap.add_argument("--window", type=int, default=3)
    ap.add_argument("--env-file", type=Path, default=None)
    ap.add_argument("--allow-var", action="append", default=[],
                    help="variable that may be read from the env file (names ending in _ROOT, _DIR, "
                         "_PATH, _HOME are allowed by default; secret-like names never)")
    args = ap.parse_args(argv)
    ALLOWED_VARS.clear()
    ALLOWED_VARS.update(args.allow_var)
    ALLOWED_VARS.update(v for v in os.environ.get("CHECK_CITATIONS_VARS", "").split(",") if v)

    env_file = args.env_file.expanduser() if args.env_file else _default_env_file()
    cwd = args.cwd
    if args.last:
        try:
            jsonl = args.transcript
            if jsonl is None:
                pdir = project_dir_for(cwd or Path.cwd(), Path("~/.claude/projects").expanduser())
                files = sorted(pdir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
                if not files:
                    raise FileNotFoundError(f"no transcript in {pdir}")
                jsonl = files[-1]
            text, tcwd = last_assistant_text(jsonl)
            if cwd is None:
                cwd = tcwd
        except (OSError, ValueError, KeyError, AttributeError) as e:
            print(f"cannot read transcript: {e}; save the answer to a file or pipe it with '-'", file=sys.stderr)
            return 2
    elif args.input == "-":
        text = sys.stdin.read()
    elif args.input:
        try:
            text = Path(args.input).read_text(encoding="utf-8")
        except OSError as e:
            print(f"cannot read {args.input}: {e}", file=sys.stderr)
            return 2
    else:
        ap.print_usage(sys.stderr)
        return 2

    cwd = cwd or Path.cwd()
    ans = parse_answer(text)
    base: Path | None = args.base
    base_note = ""
    if base is None and ans.base:
        try:
            base = Path(expand_vars(ans.base, env_file))
        except UnresolvedVariable as e:
            base = None
            base_note = str(e)

    results: list[Result] = []
    for c in ans.citations:
        if base_note and SHORT_REF_RE.match(c.ref):
            results.append(Result("FILE-MISSING", c, None, None, base_note))
            continue
        results.extend(check_citation_all(c, ans.names, base, cwd, args.window, env_file))

    for r in results:
        print(_fmt(r))
    if ans.no_source:
        print(f"{'NO-SOURCE':<13}{ans.no_source} item(s) marked as no source found")
    counts = {s: sum(1 for r in results if r.status == s) for s in STATUSES}
    counts["NO-SOURCE"] = ans.no_source
    summary = ", ".join(f"{n} {s.lower()}" for s, n in counts.items() if n)
    print("---")
    print(f"{len(results)} citations" + (f": {summary}" if summary else ""))
    return 1 if any(r.status in FAILING for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
