"""Zero-regex Arma 3 config lexer, include-graph analyzer, and surgical splicer.

Parses `description.ext` and all recursively included local `.hpp` config files
using a stateful Arma 3 tokenizer that respects `//` & `/* */` comments, Arma
doubled-quote strings (`""`, NOT C-style `\\"`), backslash preprocessor line
continuations, and `#ifdef`/`#if`/`#else`/`#endif` conditional scopes.

Splices Inventory Dumper hooks at exact verified byte offsets wrapped in
idempotent sentinel markers (`// >>> INVD_PATCHER_START: <Tag> >>>` ...
`// <<< INVD_PATCHER_END: <Tag> <<<`) without rewriting existing mission
formatting. Enforces all 7 mandatory refusal gates (`INVD-DIAG-301`, `302`,
`303`, `304`, `307`, `308`, `309`) and generates a tailored plain-English
`MANUAL_INTEGRATION_GUIDE.txt` whenever a mission config is ambiguous.

Safety Guarantee:
    Never modifies ambiguous, conditional, macro-synthesized, externally owned,
    or binarized mission configs. Never weakens `CfgRemoteExec` `mode = 0`.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from core.diagnostics import make_diag
from core.models import DiagnosticItem, IncludeMode, Severity
from core.pbo_codec import PboArchive, PboError, RAP_BINARY_MAGIC

# Reserved UI dialog IDDs used by Inventory Dumper's mission payload.
RESERVED_INVD_IDDS: frozenset[int] = frozenset({78500, 78600})

# Target root config classes managed by the mission patcher.
TARGET_CLASS_KEYS: frozenset[str] = frozenset(
    {"cfgfunctions", "rsctitles", "cfgremoteexec"}
)

# Annotated pattern for idempotent sentinel removal (re-patch & unpatch).
_SENTINEL_BLOCK_RE = re.compile(
    r"""
    (?:\r?\n)?                                     # Optional preceding blank line
    [ \t]*//\s*>>>\s*INVD_PATCHER_START:\s*        # Opening sentinel banner
    (?P<tag>[A-Za-z0-9_]+)                         # Sentinel section tag
    [^\r\n]*>>>\r?\n                               # Optional version suffix + EOL
    .*?                                            # Injected config lines
    [ \t]*//\s*<<<\s*INVD_PATCHER_END:\s*          # Closing sentinel banner
    (?P=tag)\s*<<<[ \t]*(?:\r?\n)?                 # Matching tag + trailing EOL
    """,
    re.DOTALL | re.VERBOSE,
)

# Matches literal quoted `briefingName = "...";` for optional `[InvD]` tagging.
# Intentionally ignores `$STR_...` localization references!
_LITERAL_BRIEFING_RE = re.compile(
    r"""
    (?P<prefix>\bbriefingName\s*=\s*")             # Property assignment + opening quote
    (?P<value>(?:""|[^"\r\n])*)                    # Arma doubled-quote literal value
    (?P<suffix>"\s*;)                              # Closing quote + semicolon
    """,
    re.IGNORECASE | re.VERBOSE,
)


@dataclass
class ConfigToken:
    """Single lexical token emitted by ``tokenize_arma_config``."""

    kind: str  # PREPROC, STRING, IDENT, NUMBER, PUNCT
    value: str
    start: int
    end: int
    line: int
    file_rel: str = ""
    is_external: bool = False
    cond_depth: int = 0


@dataclass
class ClassRecord:
    """Parsed declaration of a root or nested Arma 3 config class."""

    name: str
    file_rel: str
    line: int
    start_offset: int
    open_brace_offset: Optional[int]
    close_brace_offset: Optional[int]
    end_offset: int
    cond_depth: int
    is_external: bool
    base_class: Optional[str] = None
    is_forward_decl: bool = False
    is_empty_body: bool = False
    children: list["ClassRecord"] = field(default_factory=list)
    properties: dict[str, str] = field(default_factory=dict)


@dataclass
class IncludeEdge:
    """Recorded active `#include` directive discovered during graph walk."""

    owner_file: str
    raw_path: str
    resolved_rel: Optional[str]
    line: int
    is_external: bool
    escapes_root: bool


@dataclass
class ConfigMergeResult:
    """Outcome of Stage 3 config analysis and surgical splicing."""

    success: bool
    diagnostics: list[DiagnosticItem]
    injection_map: dict[str, list[str]] = field(default_factory=dict)
    merge_plan: dict[str, str] = field(default_factory=dict)
    manual_guide_text: Optional[str] = None
    remote_exec_mode: Optional[int] = None


def tokenize_arma_config(
    text: str,
    file_rel: str = "description.ext",
    is_external: bool = False,
) -> list[ConfigToken]:
    """Tokenize an Arma 3 config (`.ext`/`.hpp`) with full lexical fidelity.

    # [ARMA GOTCHA]
    # Arma 3 config string literals escape quotes by doubling them (`""`), NOT
    # with C-style `\\"`. Treating `\\"` as an escaped quote mis-parses Windows
    # paths ending with a backslash before a quote and desynchronizes brace
    # tracking across the entire file.

    Args:
        text: Plaintext contents of an Arma 3 config or header file.
        file_rel: Relative mission path of the file (for diagnostics).
        is_external: True when reading an external VFS addon header.

    Returns:
        Ordered list of ``ConfigToken`` objects with exact character offsets
        and 1-based line numbers.
    """
    tokens: list[ConfigToken] = []
    n = len(text)
    i = 0
    line = 1
    at_line_start = True

    while i < n:
        ch = text[i]

        # Track newlines and line-start status (needed for `#` directives).
        if ch == "\n":
            line += 1
            at_line_start = True
            i += 1
            continue
        if ch in (" ", "\t", "\r"):
            i += 1
            continue

        # Line comment: `// ...`
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue

        # Block comment: `/* ... */`
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i < n:
                if text[i] == "\n":
                    line += 1
                if text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                    i += 2
                    break
                i += 1
            continue

        # Preprocessor directive at line start (`#include`, `#define`, `#ifdef`, ...).
        if ch == "#" and at_line_start:
            start = i
            start_line = line
            # Consume logical line including `\` backslash line continuations,
            # while stopping before trailing `//` comments.
            while i < n:
                if text[i] == "/" and i + 1 < n and text[i + 1] == "/":
                    while i < n and text[i] != "\n":
                        i += 1
                    break
                if text[i] == "\n":
                    # Check if line ended with backslash continuation (ignoring \r).
                    prev = i - 1
                    if prev >= start and text[prev] == "\r":
                        prev -= 1
                    if prev >= start and text[prev] == "\\":
                        line += 1
                        i += 1
                        continue
                    break
                i += 1
            tokens.append(
                ConfigToken(
                    kind="PREPROC",
                    value=text[start:i],
                    start=start,
                    end=i,
                    line=start_line,
                    file_rel=file_rel,
                    is_external=is_external,
                )
            )
            at_line_start = False
            continue

        at_line_start = False

        # Arma doubled-quote string literal: `"foo ""bar"""`
        if ch == '"':
            start = i
            start_line = line
            i += 1
            while i < n:
                if text[i] == "\n":
                    line += 1
                if text[i] == '"':
                    if i + 1 < n and text[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            tokens.append(
                ConfigToken(
                    kind="STRING",
                    value=text[start:i],
                    start=start,
                    end=i,
                    line=start_line,
                    file_rel=file_rel,
                    is_external=is_external,
                )
            )
            continue

        # Punctuation delimiters
        if ch in "{};:=()[],":
            tokens.append(
                ConfigToken(
                    kind="PUNCT",
                    value=ch,
                    start=i,
                    end=i + 1,
                    line=line,
                    file_rel=file_rel,
                    is_external=is_external,
                )
            )
            i += 1
            continue

        # Identifiers (including `$STR_...` localization tokens and `__MACRO__`)
        if ch.isalpha() or ch in ("_", "$"):
            start = i
            i += 1
            while i < n and (text[i].isalnum() or text[i] in ("_", "$")):
                i += 1
            tokens.append(
                ConfigToken(
                    kind="IDENT",
                    value=text[start:i],
                    start=start,
                    end=i,
                    line=line,
                    file_rel=file_rel,
                    is_external=is_external,
                )
            )
            continue

        # Numeric literals (signed/hex/float)
        if ch.isdigit() or (ch == "-" and i + 1 < n and text[i + 1].isdigit()):
            start = i
            i += 1
            while i < n and (text[i].isalnum() or text[i] in (".", "+", "-")):
                if text[i] in ("+", "-") and text[i - 1] not in ("e", "E"):
                    break
                i += 1
            tokens.append(
                ConfigToken(
                    kind="NUMBER",
                    value=text[start:i],
                    start=start,
                    end=i,
                    line=line,
                    file_rel=file_rel,
                    is_external=is_external,
                )
            )
            continue

        # Any other operator/symbol character: advance safely
        i += 1

    return tokens


def _parse_preproc_directive(raw: str) -> tuple[str, str]:
    """Split `#<directive> <rest>` without regex backtracking."""
    body = raw.lstrip()[1:].lstrip()  # strip leading `#`
    idx = 0
    while idx < len(body) and (body[idx].isalpha() or body[idx] == "_"):
        idx += 1
    directive = body[:idx].lower()
    rest = body[idx:].strip()
    return directive, rest


def _resolve_include_relative(
    owner_rel: str,
    raw_include: str,
) -> tuple[Optional[str], bool, bool]:
    """Resolve an `#include` path relative to ``owner_rel``.

    Returns:
        Tuple ``(resolved_rel, is_external, escapes_mission_root)``.
    """
    cleaned = raw_include.strip()
    if cleaned.startswith(("\\", "/")):
        return cleaned.replace("/", "\\"), True, False

    owner_dir = owner_rel.replace("/", "\\").rsplit("\\", 1)[0] if "\\" in owner_rel.replace("/", "\\") else ""
    stack = [seg for seg in owner_dir.split("\\") if seg]
    for seg in cleaned.replace("/", "\\").split("\\"):
        if not seg or seg == ".":
            continue
        if seg == "..":
            if not stack:
                return None, False, True
            stack.pop()
        else:
            stack.append(seg)
    return "\\".join(stack), False, False


def _find_case_insensitive_file(root: Path, rel_path: str) -> Optional[Path]:
    """Resolve ``rel_path`` inside ``root`` case-insensitively on any OS."""
    parts = [p for p in rel_path.replace("/", "\\").split("\\") if p]
    current = root
    for part in parts:
        exact = current / part
        if exact.exists():
            current = exact
            continue
        if not current.is_dir():
            return None
        match = None
        part_low = part.lower()
        try:
            for child in current.iterdir():
                if child.name.lower() == part_low:
                    match = child
                    break
        except OSError:
            return None
        if match is None:
            return None
        current = match
    return current if current.is_file() else None


class _ConfigAnalyzer:
    """Flattens a mission's local `#include` graph and extracts root classes."""

    def __init__(
        self,
        read_local_file,
        external_files: Optional[dict[str, str]] = None,
    ) -> None:
        self._read_local = read_local_file
        self._externals_lower: dict[str, tuple[str, str]] = {
            k.replace("/", "\\").lower(): (k, v)
            for k, v in (external_files or {}).items()
        }
        self.diagnostics: list[DiagnosticItem] = []
        self.flattened: list[ConfigToken] = []
        self.includes: list[IncludeEdge] = []
        self.defined_macros: dict[str, str] = {}
        self.target_macros: set[str] = set()
        self.refusal_reason: Optional[tuple[str, str, int, str]] = None

    def _record_refusal(
        self,
        code: str,
        file_rel: str,
        line: int,
        detail: str,
    ) -> None:
        if self.refusal_reason is None:
            self.refusal_reason = (code, file_rel, line, detail)
        self.diagnostics.append(
            make_diag(code, technical_details=f"{file_rel}:{line} — {detail}")
        )

    def walk_file(
        self,
        file_rel: str,
        text: str,
        include_stack: list[str],
        is_external: bool = False,
        inherited_cond_depth: int = 0,
    ) -> None:
        """Tokenize ``file_rel``, follow `#include`s, and track preprocessor scopes."""
        tokens = tokenize_arma_config(text, file_rel=file_rel, is_external=is_external)
        cond_depth = inherited_cond_depth

        for tok in tokens:
            if tok.kind != "PREPROC":
                tok.cond_depth = cond_depth
                self.flattened.append(tok)
                continue

            directive, rest = _parse_preproc_directive(tok.value)

            if directive in ("ifdef", "ifndef", "if"):
                cond_depth += 1
                continue
            if directive in ("elif", "else"):
                continue
            if directive == "endif":
                cond_depth = max(inherited_cond_depth, cond_depth - 1)
                continue

            if directive == "define":
                # Track macro name + body to detect macro-synthesized target classes.
                if rest:
                    m_name = ""
                    idx = 0
                    while idx < len(rest) and (rest[idx].isalnum() or rest[idx] == "_"):
                        idx += 1
                    m_name = rest[:idx]
                    m_body = rest[idx:].strip()
                    if m_name:
                        self.defined_macros[m_name] = m_body
                        body_low = m_body.lower()
                        if any(
                            tgt in body_low for tgt in TARGET_CLASS_KEYS
                        ):
                            self.target_macros.add(m_name)
                continue

            if directive == "include":
                # Detect dynamic `#include MACRO` (not wrapped in `"..."` or `<...>`).
                if not rest or rest[0] not in ('"', "<"):
                    self._record_refusal(
                        "INVD-DIAG-303",
                        file_rel,
                        tok.line,
                        f"Dynamic macro include '{tok.value.strip()}' cannot be statically resolved.",
                    )
                    continue

                close_ch = '"' if rest[0] == '"' else ">"
                end_q = rest.find(close_ch, 1)
                if end_q == -1:
                    self._record_refusal(
                        "INVD-DIAG-303",
                        file_rel,
                        tok.line,
                        f"Malformed #include directive '{tok.value.strip()}'.",
                    )
                    continue

                raw_inc = rest[1:end_q].strip()
                is_angle = rest[0] == "<"
                resolved_rel, is_ext_inc, escapes = _resolve_include_relative(
                    file_rel, raw_inc
                )
                if is_angle:
                    is_ext_inc = True

                self.includes.append(
                    IncludeEdge(
                        owner_file=file_rel,
                        raw_path=raw_inc,
                        resolved_rel=resolved_rel,
                        line=tok.line,
                        is_external=is_ext_inc or is_external,
                        escapes_root=escapes,
                    )
                )

                # External VFS include (`\x\...` or `<...>`): audit if text provided.
                if is_ext_inc or is_external:
                    lookup_key = (resolved_rel or raw_inc).replace("/", "\\").lower()
                    if lookup_key in self._externals_lower:
                        ext_name, ext_text = self._externals_lower[lookup_key]
                        if lookup_key not in include_stack:
                            self.walk_file(
                                ext_name,
                                ext_text,
                                include_stack + [lookup_key],
                                is_external=True,
                                inherited_cond_depth=cond_depth,
                            )
                    continue

                if escapes or resolved_rel is None:
                    # Parent escape outside mission root; Stage 5 catches this too.
                    continue

                res_low = resolved_rel.lower()
                if res_low in include_stack:
                    self._record_refusal(
                        "INVD-DIAG-310",
                        file_rel,
                        tok.line,
                        f"Circular #include detected: {' -> '.join(include_stack + [resolved_rel])}.",
                    )
                    continue

                # Skip our own invd\ files during user-mission scanning.
                if res_low.startswith("invd\\"):
                    continue

                loaded = self._read_local(resolved_rel)
                if loaded is None:
                    continue
                actual_rel, raw_bytes = loaded
                if raw_bytes.startswith(RAP_BINARY_MAGIC):
                    self._record_refusal(
                        "INVD-DIAG-309",
                        actual_rel,
                        1,
                        f"Included header '{actual_rel}' is binarized (raP format).",
                    )
                    continue

                child_text = raw_bytes.decode("utf-8-sig", errors="replace")
                self.walk_file(
                    actual_rel,
                    child_text,
                    include_stack + [res_low],
                    is_external=False,
                    inherited_cond_depth=cond_depth,
                )

    def parse_root_classes(self) -> list[ClassRecord]:
        """Parse top-level classes & validate brace balance across flattened stream."""
        tokens = self.flattened
        n = len(tokens)
        idx = 0
        root_classes: list[ClassRecord] = []

        # First pass: check global brace balance & IDD collisions (`INVD-DIAG-301`/`314`).
        brace_stack: list[ConfigToken] = []
        for pos, tok in enumerate(tokens):
            if tok.kind == "PUNCT" and tok.value == "{":
                brace_stack.append(tok)
            elif tok.kind == "PUNCT" and tok.value == "}":
                if not brace_stack:
                    self._record_refusal(
                        "INVD-DIAG-301",
                        tok.file_rel,
                        tok.line,
                        "Unexpected closing '}' with no matching '{'.",
                    )
                    return []
                open_tok = brace_stack.pop()
                if open_tok.file_rel.lower() != tok.file_rel.lower():
                    self._record_refusal(
                        "INVD-DIAG-301",
                        tok.file_rel,
                        tok.line,
                        (
                            f"Class block opened in '{open_tok.file_rel}:{open_tok.line}' "
                            f"but closed in different file '{tok.file_rel}:{tok.line}'."
                        ),
                    )
                    return []

            # Check for reserved Inventory Dumper dialog IDD collision (`78500`/`78600`).
            if (
                not tok.is_external
                and not tok.file_rel.lower().startswith("invd\\")
                and tok.kind == "IDENT"
                and tok.value.lower() == "idd"
                and pos + 2 < n
                and tokens[pos + 1].kind == "PUNCT"
                and tokens[pos + 1].value == "="
                and tokens[pos + 2].kind == "NUMBER"
            ):
                try:
                    idd_val = int(tokens[pos + 2].value)
                except ValueError:
                    idd_val = -1
                if idd_val in RESERVED_INVD_IDDS:
                    self._record_refusal(
                        "INVD-DIAG-314",
                        tok.file_rel,
                        tok.line,
                        f"Mission defines conflicting UI dialog idd = {idd_val}.",
                    )

        if brace_stack:
            unclosed = brace_stack[-1]
            self._record_refusal(
                "INVD-DIAG-301",
                unclosed.file_rel,
                unclosed.line,
                f"Unclosed '{{' brace opened at line {unclosed.line}.",
            )
            return []

        # Second pass: parse top-level class definitions and detect macro synthesis.
        def parse_class_at(start_idx: int) -> tuple[Optional[ClassRecord], int]:
            class_kw = tokens[start_idx]
            cur = start_idx + 1
            if cur >= n or tokens[cur].kind != "IDENT":
                return None, cur
            name_tok = tokens[cur]
            cur += 1

            # Check if class name itself is a macro synthesizing a target class!
            if name_tok.value in self.target_macros:
                self._record_refusal(
                    "INVD-DIAG-303",
                    name_tok.file_rel,
                    name_tok.line,
                    f"Class name '{name_tok.value}' is defined via a target-synthesizing macro.",
                )

            base_cls: Optional[str] = None
            if cur < n and tokens[cur].kind == "PUNCT" and tokens[cur].value == ":":
                cur += 1
                if cur < n and tokens[cur].kind == "IDENT":
                    base_cls = tokens[cur].value
                    cur += 1

            # Forward declaration: `class Foo;`
            if cur < n and tokens[cur].kind == "PUNCT" and tokens[cur].value == ";":
                rec = ClassRecord(
                    name=name_tok.value,
                    file_rel=class_kw.file_rel,
                    line=class_kw.line,
                    start_offset=class_kw.start,
                    open_brace_offset=None,
                    close_brace_offset=None,
                    end_offset=tokens[cur].end,
                    cond_depth=class_kw.cond_depth,
                    is_external=class_kw.is_external,
                    base_class=base_cls,
                    is_forward_decl=True,
                    is_empty_body=True,
                )
                return rec, cur + 1

            if cur >= n or tokens[cur].kind != "PUNCT" or tokens[cur].value != "{":
                return None, cur

            open_tok = tokens[cur]
            cur += 1
            body_start_idx = cur
            depth = 1
            children: list[ClassRecord] = []
            props: dict[str, str] = {}

            while cur < n and depth > 0:
                t = tokens[cur]
                if t.kind == "PUNCT" and t.value == "{":
                    depth += 1
                    cur += 1
                elif t.kind == "PUNCT" and t.value == "}":
                    depth -= 1
                    if depth == 0:
                        close_tok = t
                        cur += 1
                        end_off = close_tok.end
                        if cur < n and tokens[cur].kind == "PUNCT" and tokens[cur].value == ";":
                            end_off = tokens[cur].end
                            cur += 1
                        is_empty = (close_tok is tokens[body_start_idx])
                        rec = ClassRecord(
                            name=name_tok.value,
                            file_rel=class_kw.file_rel,
                            line=class_kw.line,
                            start_offset=class_kw.start,
                            open_brace_offset=open_tok.start,
                            close_brace_offset=close_tok.start,
                            end_offset=end_off,
                            cond_depth=class_kw.cond_depth,
                            is_external=class_kw.is_external,
                            base_class=base_cls,
                            is_forward_decl=False,
                            is_empty_body=is_empty,
                            children=children,
                            properties=props,
                        )
                        return rec, cur
                    cur += 1
                elif depth == 1 and t.kind == "IDENT" and t.value.lower() == "class":
                    child_rec, next_cur = parse_class_at(cur)
                    if child_rec is not None:
                        children.append(child_rec)
                    cur = next_cur if next_cur > cur else cur + 1
                elif (
                    depth == 1
                    and t.kind == "IDENT"
                    and cur + 2 < n
                    and tokens[cur + 1].kind == "PUNCT"
                    and tokens[cur + 1].value == "="
                ):
                    props[t.value.lower()] = tokens[cur + 2].value
                    cur += 3
                else:
                    cur += 1

            return None, cur

        while idx < n:
            tok = tokens[idx]
            if tok.kind == "IDENT" and tok.value.lower() == "class":
                rec, next_idx = parse_class_at(idx)
                if rec is not None:
                    root_classes.append(rec)
                idx = next_idx if next_idx > idx else idx + 1
                continue

            # Detect root-level macro invocation synthesizing a target class:
            # e.g., `DEFINE_MY_FUNCS` (whose body defines `class CfgFunctions`)
            # OR `MAKE_BLOCK(CfgFunctions)` where macro arg names a target class.
            if tok.kind == "IDENT" and tok.value in self.defined_macros:
                if tok.value in self.target_macros:
                    self._record_refusal(
                        "INVD-DIAG-303",
                        tok.file_rel,
                        tok.line,
                        f"Macro '{tok.value}' synthesizes a target config class at root scope.",
                    )
                elif (
                    idx + 1 < n
                    and tokens[idx + 1].kind == "PUNCT"
                    and tokens[idx + 1].value == "("
                ):
                    scan = idx + 2
                    paren_depth = 1
                    while scan < n and paren_depth > 0:
                        if tokens[scan].kind == "PUNCT" and tokens[scan].value == "(":
                            paren_depth += 1
                        elif tokens[scan].kind == "PUNCT" and tokens[scan].value == ")":
                            paren_depth -= 1
                        elif (
                            tokens[scan].kind == "IDENT"
                            and tokens[scan].value.lower() in TARGET_CLASS_KEYS
                        ):
                            self._record_refusal(
                                "INVD-DIAG-303",
                                tok.file_rel,
                                tok.line,
                                (
                                    f"Macro invocation '{tok.value}(...)' references "
                                    f"target class '{tokens[scan].value}'."
                                ),
                            )
                        scan += 1
            idx += 1

        return root_classes


def strip_patcher_sentinels(text: str) -> tuple[str, list[str]]:
    """Remove all `INVD_PATCHER_START/END` sentinel blocks cleanly from config text.

    Args:
        text: Contents of `description.ext` or an included `.hpp` file.

    Returns:
        Tuple of ``(cleaned_text, removed_tags)``.
    """
    removed: list[str] = []

    def _collect(match: re.Match[str]) -> str:
        removed.append(match.group("tag"))
        return "\n"

    cleaned = _SENTINEL_BLOCK_RE.sub(_collect, text)
    # Collapse excessive trailing blank lines while keeping tidy EOF newline.
    if removed:
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned, removed


def strip_all_sentinels_in_dir(
    mission_dir: Path,
    hinted_files: Optional[list[str]] = None,
) -> list[str]:
    """Strip patcher sentinel blocks from all mission config files (for re-patch/unpatch).

    Args:
        mission_dir: Staged mission directory.
        hinted_files: Optional relative paths recorded in `.invd_patch_manifest.json`.

    Returns:
        List of relative paths from which at least one sentinel block was removed.
    """
    modified_files: list[str] = []
    candidates: list[Path] = []
    seen: set[str] = set()

    for rel in hinted_files or []:
        found = _find_case_insensitive_file(mission_dir, rel)
        if found is not None:
            key = str(found.resolve()).lower()
            if key not in seen:
                seen.add(key)
                candidates.append(found)

    for root, dirs, files in os.walk(mission_dir):
        # Never scan inside invd\ payload folder itself.
        dirs[:] = [d for d in dirs if d.lower() != "invd"]
        for fname in files:
            low = fname.lower()
            if low == "description.ext" or low.endswith((".hpp", ".ext", ".h")):
                full = Path(root) / fname
                key = str(full.resolve()).lower()
                if key not in seen:
                    seen.add(key)
                    candidates.append(full)

    for cfg_path in candidates:
        try:
            raw = cfg_path.read_bytes()
        except OSError:
            continue
        if raw.startswith(RAP_BINARY_MAGIC):
            continue
        has_bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig", errors="replace")
        if "INVD_PATCHER_START:" not in text:
            continue
        cleaned, tags = strip_patcher_sentinels(text)
        if tags:
            out_bytes = (b"\xef\xbb\xbf" if has_bom else b"") + cleaned.encode("utf-8")
            cfg_path.write_bytes(out_bytes)
            rel_str = cfg_path.relative_to(mission_dir).as_posix().replace("/", "\\")
            modified_files.append(rel_str)

    return modified_files


def _relative_prefix_to_root(file_rel: str) -> str:
    """Compute exact `..\\` depth prefix to reach mission root from ``file_rel``."""
    norm = file_rel.replace("/", "\\").strip("\\")
    depth = norm.count("\\")
    return "..\\" * depth


def build_manual_integration_guide(
    reason_diag: DiagnosticItem,
    mission_label: str = "Your Mission",
    include_remote_exec_whitelist: bool = False,
) -> str:
    """Generate a tailored plain-English `MANUAL_INTEGRATION_GUIDE.txt` on refusal.

    Args:
        reason_diag: Primary fatal diagnostic that triggered safe refusal.
        mission_label: Friendly mission name for the guide header.
        include_remote_exec_whitelist: Include `CfgRemoteExec` whitelist snippet.

    Returns:
        Formatted plain-English manual integration guide text.
    """
    remote_block = ""
    if include_remote_exec_whitelist:
        remote_block = (
            "\n4. Inside `class CfgRemoteExec >> class Functions` (when mode = 1), add:\n"
            "       class ivn_mis_fnc_stripUnit { allowedTargets = 0; };\n"
        )

    return (
        "========================================================================\n"
        "INVENTORY DUMPER — MANUAL INTEGRATION GUIDE\n"
        "========================================================================\n"
        f"Mission     : {mission_label}\n"
        f"Stopped At  : [{reason_diag.code}] {reason_diag.title}\n"
        f"Reason      : {reason_diag.what_happened}\n"
        f"Detail      : {reason_diag.technical_details or 'See diagnostic report'}\n"
        "\n"
        "WHY AUTOMATIC PATCHING STOPPED:\n"
        "  The patcher refused to guess on an ambiguous config layout so your\n"
        "  mission file stays 100% safe and uncorrupted.\n"
        "\n"
        "HOW TO INTEGRATE INVENTORY DUMPER MANUALLY (3 SHORT STEPS):\n"
        "  1. Copy the `invd\\` folder into your unpacked mission root (next to\n"
        "     `mission.sqm` and `description.ext`).\n"
        "  2. In `description.ext` (or the active header containing these blocks),\n"
        "     add these three `#include` lines:\n"
        "\n"
        "     A) Inside `class CfgFunctions { ... };` (or add at bottom if absent):\n"
        '        #include "invd\\cfgFunctions.hpp"\n'
        "\n"
        "     B) Inside `class RscTitles { ... };` (or add at bottom if absent):\n"
        '        #include "invd\\ui\\hud.hpp"\n'
        "\n"
        "     C) At root level of `description.ext`:\n"
        '        #include "invd\\ui\\dialogs.hpp"\n'
        f"{remote_block}\n"
        "  3. (Optional) Merge `<Package name=\"InventoryDumper\">` into your\n"
        "     `stringtable.xml` right before `</Project>`.\n"
        "  4. Pack your mission folder into `<Mission>_ID.<World>.pbo` and upload\n"
        "     it to your server's `mpmissions` directory.\n"
        "========================================================================\n"
    )


def merge_mission_configs(
    mission_dir: Path,
    payload_version: str = "2.2.0",
    external_files: Optional[dict[str, str]] = None,
    append_briefing_tag: bool = True,
    mission_label: str = "Mission",
) -> ConfigMergeResult:
    """Analyze and surgically splice Inventory Dumper hooks into `description.ext`.

    Enforces all 7 refusal gates (`INVD-DIAG-301`, `302`, `303`, `304`, `307`,
    `308`, `309`), circular include detection (`310`), IDD collision checks
    (`314`), and mode-aware `CfgRemoteExec` policy (`305`/`306`).

    Args:
        mission_dir: Isolated temporary mission staging directory.
        payload_version: Semantic version stamped inside sentinel comments.
        external_files: Optional map of external VFS include paths -> text
            (supplied by Option A so external classes can be audited).
        append_briefing_tag: Append ` [InvD]` to literal quoted `briefingName`
            values (leaves `$STR_` localization keys untouched).
        mission_label: Mission display name for manual guide generation.

    Returns:
        ``ConfigMergeResult`` with diagnostics, injection map, and optional
        ``manual_guide_text`` if a refusal gate tripped.
    """
    diags: list[DiagnosticItem] = []

    # Locate or create description.ext at mission root.
    desc_path = _find_case_insensitive_file(mission_dir, "description.ext")
    if desc_path is None:
        desc_path = mission_dir / "description.ext"
        desc_path.write_text("// Mission description.ext\n", encoding="utf-8")
        diags.append(
            make_diag(
                "INVD-DIAG-311",
                technical_details="No description.ext existed at mission root; created minimal file.",
            )
        )

    desc_raw = desc_path.read_bytes()
    if desc_raw.startswith(RAP_BINARY_MAGIC):
        refusal = make_diag(
            "INVD-DIAG-309",
            technical_details=f"'{desc_path.name}' begins with binary \\x00raP header.",
        )
        diags.append(refusal)
        return ConfigMergeResult(
            success=False,
            diagnostics=diags,
            manual_guide_text=build_manual_integration_guide(refusal, mission_label),
        )

    def _read_local(rel_path: str) -> Optional[tuple[str, bytes]]:
        found = _find_case_insensitive_file(mission_dir, rel_path)
        if found is None:
            return None
        actual_rel = found.relative_to(mission_dir).as_posix().replace("/", "\\")
        return actual_rel, found.read_bytes()

    analyzer = _ConfigAnalyzer(_read_local, external_files=external_files)
    desc_text = desc_raw.decode("utf-8-sig", errors="replace")
    analyzer.walk_file(
        desc_path.name,
        desc_text,
        include_stack=[desc_path.name.lower()],
        is_external=False,
    )
    root_classes = analyzer.parse_root_classes()
    diags.extend(analyzer.diagnostics)

    if any(d.severity == Severity.FATAL for d in diags):
        primary_fatal = next(d for d in diags if d.severity == Severity.FATAL)
        return ConfigMergeResult(
            success=False,
            diagnostics=diags,
            manual_guide_text=build_manual_integration_guide(primary_fatal, mission_label),
        )

    # Group discovered root declarations for our 3 target classes.
    by_target: dict[str, list[ClassRecord]] = {
        "cfgfunctions": [],
        "rsctitles": [],
        "cfgremoteexec": [],
    }
    for cls in root_classes:
        low = cls.name.lower()
        if low in by_target:
            by_target[low].append(cls)

    def _fail_gate(code: str, cls: ClassRecord, detail: str) -> ConfigMergeResult:
        diag = make_diag(
            code,
            technical_details=f"{cls.file_rel}:{cls.line} — {detail}",
        )
        diags.append(diag)
        return ConfigMergeResult(
            success=False,
            diagnostics=diags,
            manual_guide_text=build_manual_integration_guide(diag, mission_label),
        )

    # Validate duplicate root classes (INVD-DIAG-307) across all 3 targets.
    for target_key, records in by_target.items():
        full_defs = [r for r in records if not r.is_forward_decl]
        if len(full_defs) > 1:
            locs = ", ".join(f"{r.file_rel}:{r.line}" for r in full_defs)
            return _fail_gate(
                "INVD-DIAG-307",
                full_defs[1],
                f"Duplicate root class '{full_defs[0].name}' declared at {locs}.",
            )

    # Helper to pick the single active class record for a target key.
    def _pick_target(key: str) -> Optional[ClassRecord]:
        recs = by_target[key]
        if not recs:
            return None
        full_defs = [r for r in recs if not r.is_forward_decl]
        return full_defs[0] if full_defs else recs[0]

    cfg_functions = _pick_target("cfgfunctions")
    rsc_titles = _pick_target("rsctitles")
    cfg_remote_exec = _pick_target("cfgremoteexec")

    # Validate refusal gates 302 (conditional), 304 (external), 308 (inherited empty)
    # on CfgFunctions and RscTitles (both MUST be spliced or appended).
    for cls in (cfg_functions, rsc_titles):
        if cls is None:
            continue
        if cls.is_external:
            return _fail_gate(
                "INVD-DIAG-304",
                cls,
                f"Class '{cls.name}' is defined inside external addon file '{cls.file_rel}'.",
            )
        if cls.cond_depth > 0:
            return _fail_gate(
                "INVD-DIAG-302",
                cls,
                f"Class '{cls.name}' is declared inside a conditional #ifdef/#if branch.",
            )
        if cls.is_forward_decl or (cls.base_class is not None and cls.is_empty_body):
            return _fail_gate(
                "INVD-DIAG-308",
                cls,
                (
                    f"Class '{cls.name}' uses inherited empty or forward-declaration syntax "
                    f"(base={cls.base_class!r})."
                ),
            )

    # Evaluate CfgRemoteExec policy (mode 2 / absent -> no-op, mode 1 -> whitelist,
    # mode 0 -> preserve untouched + INVD-DIAG-305 WARNING).
    remote_mode: Optional[int] = None
    remote_functions_cls: Optional[ClassRecord] = None
    need_remote_whitelist = False

    if cfg_remote_exec is None:
        diags.append(
            make_diag(
                "INVD-DIAG-306",
                technical_details="No CfgRemoteExec block defined (default allow-all); no edit needed.",
            )
        )
    else:
        for child in cfg_remote_exec.children:
            if child.name.lower() == "functions" and not child.is_forward_decl:
                remote_functions_cls = child
                break

        raw_mode = (
            remote_functions_cls.properties.get("mode")
            if remote_functions_cls is not None
            else cfg_remote_exec.properties.get("mode")
        )
        if raw_mode is not None:
            try:
                remote_mode = int(raw_mode)
            except ValueError:
                remote_mode = 2
        else:
            remote_mode = 2

        if remote_mode == 0:
            # Never weaken mode = 0!
            diags.append(
                make_diag(
                    "INVD-DIAG-305",
                    technical_details=(
                        f"Detected CfgRemoteExec >> Functions >> mode = 0 in "
                        f"'{cfg_remote_exec.file_rel}:{cfg_remote_exec.line}'; left untouched."
                    ),
                )
            )
        elif remote_mode == 1:
            already_listed = False
            if remote_functions_cls is not None:
                already_listed = any(
                    c.name.lower() == "ivn_mis_fnc_stripunit"
                    for c in remote_functions_cls.children
                )
            if already_listed:
                diags.append(
                    make_diag(
                        "INVD-DIAG-306",
                        technical_details=(
                            "CfgRemoteExec mode = 1 already whitelists ivn_mis_fnc_stripUnit."
                        ),
                    )
                )
            else:
                # We MUST edit CfgRemoteExec -> enforce refusal gates 304/302/308!
                if cfg_remote_exec.is_external:
                    return _fail_gate(
                        "INVD-DIAG-304",
                        cfg_remote_exec,
                        "CfgRemoteExec (mode = 1) lives inside an external read-only addon header.",
                    )
                if cfg_remote_exec.cond_depth > 0 or (
                    remote_functions_cls is not None and remote_functions_cls.cond_depth > 0
                ):
                    return _fail_gate(
                        "INVD-DIAG-302",
                        cfg_remote_exec,
                        "CfgRemoteExec (mode = 1) is declared inside a conditional #ifdef/#if block.",
                    )
                if cfg_remote_exec.is_forward_decl or (
                    cfg_remote_exec.base_class is not None and cfg_remote_exec.is_empty_body
                ):
                    return _fail_gate(
                        "INVD-DIAG-308",
                        cfg_remote_exec,
                        "CfgRemoteExec uses inherited empty or forward-declaration syntax.",
                    )
                need_remote_whitelist = True
                diags.append(
                    make_diag(
                        "INVD-DIAG-306",
                        technical_details=(
                            f"CfgRemoteExec mode = 1 detected in "
                            f"'{cfg_remote_exec.file_rel}'; whitelisting ivn_mis_fnc_stripUnit."
                        ),
                    )
                )
        else:
            diags.append(
                make_diag(
                    "INVD-DIAG-306",
                    technical_details=(
                        f"CfgRemoteExec mode = {remote_mode} (Allow All) in "
                        f"'{cfg_remote_exec.file_rel}'; no edit required."
                    ),
                )
            )

    # ------------------------------------------------------------------
    # Plan surgical byte-span edits per file (applied in descending offset order).
    # ------------------------------------------------------------------
    # Map: rel_path -> list[(offset_or_none_for_append, tag, snippet)]
    file_edits: dict[str, list[tuple[Optional[int], str, str]]] = {}
    merge_plan: dict[str, str] = {}
    injection_map: dict[str, list[str]] = {}

    def _queue_edit(rel_file: str, offset: Optional[int], tag: str, snippet: str) -> None:
        file_edits.setdefault(rel_file, []).append((offset, tag, snippet))
        injection_map.setdefault(rel_file, [])
        if tag not in injection_map[rel_file]:
            injection_map[rel_file].append(tag)

    # 1. CfgFunctions
    if cfg_functions is not None and cfg_functions.close_brace_offset is not None:
        rel_pfx = _relative_prefix_to_root(cfg_functions.file_rel)
        snippet = (
            f"\n    // >>> INVD_PATCHER_START: CfgFunctions v{payload_version} >>>\n"
            f'    #include "{rel_pfx}invd\\cfgFunctions.hpp"\n'
            "    // <<< INVD_PATCHER_END: CfgFunctions <<<\n"
        )
        _queue_edit(cfg_functions.file_rel, cfg_functions.close_brace_offset, "CfgFunctions", snippet)
        merge_plan["CfgFunctions"] = f"Spliced inside existing block in {cfg_functions.file_rel}"
    else:
        snippet = (
            f"\n// >>> INVD_PATCHER_START: CfgFunctions v{payload_version} >>>\n"
            "class CfgFunctions {\n"
            '    #include "invd\\cfgFunctions.hpp"\n'
            "};\n"
            "// <<< INVD_PATCHER_END: CfgFunctions <<<\n"
        )
        _queue_edit(desc_path.name, None, "CfgFunctions", snippet)
        merge_plan["CfgFunctions"] = f"Appended root block in {desc_path.name}"

    # 2. RscTitles
    if rsc_titles is not None and rsc_titles.close_brace_offset is not None:
        rel_pfx = _relative_prefix_to_root(rsc_titles.file_rel)
        snippet = (
            f"\n    // >>> INVD_PATCHER_START: RscTitles v{payload_version} >>>\n"
            f'    #include "{rel_pfx}invd\\ui\\hud.hpp"\n'
            "    // <<< INVD_PATCHER_END: RscTitles <<<\n"
        )
        _queue_edit(rsc_titles.file_rel, rsc_titles.close_brace_offset, "RscTitles", snippet)
        merge_plan["RscTitles"] = f"Spliced inside existing block in {rsc_titles.file_rel}"
    else:
        snippet = (
            f"\n// >>> INVD_PATCHER_START: RscTitles v{payload_version} >>>\n"
            "class RscTitles {\n"
            '    #include "invd\\ui\\hud.hpp"\n'
            "};\n"
            "// <<< INVD_PATCHER_END: RscTitles <<<\n"
        )
        _queue_edit(desc_path.name, None, "RscTitles", snippet)
        merge_plan["RscTitles"] = f"Appended root block in {desc_path.name}"

    # 3. Root-level Dialogs include (zero CfgSounds injection!)
    dialogs_snippet = (
        f"\n// >>> INVD_PATCHER_START: Dialogs v{payload_version} >>>\n"
        '#include "invd\\ui\\dialogs.hpp"\n'
        "// <<< INVD_PATCHER_END: Dialogs <<<\n"
    )
    _queue_edit(desc_path.name, None, "Dialogs", dialogs_snippet)
    merge_plan["Dialogs"] = f"Appended root #include in {desc_path.name} (zero CfgSounds)"

    # 4. CfgRemoteExec (only when mode == 1 and not already whitelisted)
    if need_remote_whitelist and cfg_remote_exec is not None:
        if (
            remote_functions_cls is not None
            and remote_functions_cls.close_brace_offset is not None
        ):
            re_snippet = (
                f"\n        // >>> INVD_PATCHER_START: CfgRemoteExec v{payload_version} >>>\n"
                "        class ivn_mis_fnc_stripUnit { allowedTargets = 0; };\n"
                "        // <<< INVD_PATCHER_END: CfgRemoteExec <<<\n"
            )
            _queue_edit(
                remote_functions_cls.file_rel,
                remote_functions_cls.close_brace_offset,
                "CfgRemoteExec",
                re_snippet,
            )
            merge_plan["CfgRemoteExec"] = (
                f"Whitelisted ivn_mis_fnc_stripUnit in {remote_functions_cls.file_rel} (mode = 1)"
            )
        elif cfg_remote_exec.close_brace_offset is not None:
            re_snippet = (
                f"\n    // >>> INVD_PATCHER_START: CfgRemoteExec v{payload_version} >>>\n"
                "    class Functions {\n"
                "        class ivn_mis_fnc_stripUnit { allowedTargets = 0; };\n"
                "    };\n"
                "    // <<< INVD_PATCHER_END: CfgRemoteExec <<<\n"
            )
            _queue_edit(
                cfg_remote_exec.file_rel,
                cfg_remote_exec.close_brace_offset,
                "CfgRemoteExec",
                re_snippet,
            )
            merge_plan["CfgRemoteExec"] = (
                f"Added Functions whitelist in {cfg_remote_exec.file_rel} (mode = 1)"
            )
    elif remote_mode == 0:
        merge_plan["CfgRemoteExec"] = "Preserved untouched (mode = 0; PVH fallback active)"
    else:
        merge_plan["CfgRemoteExec"] = "No edit needed (mode = 2 or absent)"

    # Apply all edits per file safely (splice offsets descending first, then appends).
    for rel_file, edits_for_file in file_edits.items():
        disk_path = _find_case_insensitive_file(mission_dir, rel_file)
        if disk_path is None:
            continue
        raw_bytes = disk_path.read_bytes()
        has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
        content = raw_bytes.decode("utf-8-sig", errors="replace")
        newline = "\r\n" if "\r\n" in content else "\n"

        splices = [(off, tag, snip) for off, tag, snip in edits_for_file if off is not None]
        appends = [(tag, snip) for off, tag, snip in edits_for_file if off is None]

        # Apply splices in descending byte offset order so earlier indices never shift.
        for offset, _tag, snippet in sorted(splices, key=lambda item: item[0], reverse=True):
            styled = snippet.replace("\r\n", "\n").replace("\n", newline)
            content = content[:offset] + styled + content[offset:]

        # Apply optional `[InvD]` tag to literal quoted briefingName in description.ext
        # (never modifies `$STR_` localization keys!).
        if append_briefing_tag and rel_file.lower() == desc_path.name.lower():
            def _tag_briefing(m: re.Match[str]) -> str:
                val = m.group("value")
                if "[invd]" in val.lower():
                    return m.group(0)
                return f"{m.group('prefix')}{val} [InvD]{m.group('suffix')}"

            content = _LITERAL_BRIEFING_RE.sub(_tag_briefing, content, count=1)

        # Apply root appends at end of file.
        if appends:
            if content and not content.endswith(("\n", "\r")):
                content += newline
            for _tag, snippet in appends:
                content += snippet.replace("\r\n", "\n").replace("\n", newline)

        out_bytes = (b"\xef\xbb\xbf" if has_bom else b"") + content.encode("utf-8")
        disk_path.write_bytes(out_bytes)

    return ConfigMergeResult(
        success=True,
        diagnostics=diags,
        injection_map=injection_map,
        merge_plan=merge_plan,
        manual_guide_text=None,
        remote_exec_mode=remote_mode,
    )


def verify_packed_configs(
    archive: PboArchive,
    is_antistasi: bool = False,
    expected_mission_group: Optional[str] = None,
    include_mode: IncludeMode = IncludeMode.BUNDLE_OPTION_B,
    option_a_external_files: Optional[dict[str, str]] = None,
) -> list[DiagnosticItem]:
    """Post-flight verify configs directly inside a newly sealed `.pbo` archive.

    Checks:
      1. Balanced braces and valid syntax across `description.ext` + all local
         includes (`INVD-DIAG-503`).
      2. Zero active `#include` directives escaping above mission root (`INVD-DIAG-504`).
      3. Presence of Inventory Dumper's 3 injected `#include` hooks (`INVD-DIAG-503`).
      4. Preservation of Antistasi `missionGroup` (`INVD-DIAG-507`).

    Args:
        archive: Re-opened packed `.pbo` archive being verified before commit.
        is_antistasi: True when verifying an Antistasi mission output.
        expected_mission_group: Expected `missionGroup` string from source map.
        include_mode: Antistasi include mode used during staging.
        option_a_external_files: Audited external headers for Option A verification.

    Returns:
        List of any fatal ``DiagnosticItem`` findings (empty when all pass).
    """
    diags: list[DiagnosticItem] = []

    desc_entry = archive.get_entry("description.ext")
    if desc_entry is None:
        diags.append(
            make_diag(
                "INVD-DIAG-503",
                technical_details="Packed PBO is missing description.ext at mission root.",
            )
        )
        return diags

    try:
        desc_raw = archive.read_entry_bytes(desc_entry)
    except PboError as exc:
        diags.append(exc.diagnostic)
        return diags

    desc_text = desc_raw.decode("utf-8-sig", errors="replace")

    def _read_from_pbo(rel_path: str) -> Optional[tuple[str, bytes]]:
        entry = archive.get_entry(rel_path)
        if entry is None:
            return None
        return entry.filename, archive.read_entry_bytes(entry)

    analyzer = _ConfigAnalyzer(_read_from_pbo, external_files=option_a_external_files)
    analyzer.walk_file(
        desc_entry.filename,
        desc_text,
        include_stack=[desc_entry.filename.lower()],
        is_external=False,
    )
    analyzer.parse_root_classes()

    # Check for unbalanced braces or include cycles caught during post-flight re-parse.
    for d in analyzer.diagnostics:
        if d.severity == Severity.FATAL:
            diags.append(
                make_diag(
                    "INVD-DIAG-503",
                    technical_details=f"Post-flight config re-parse failed: [{d.code}] {d.technical_details}",
                )
            )

    # Check every active `#include` edge for parent escapes (`INVD-DIAG-504`) and missing local files (`503`).
    resolved_includes_lower: set[str] = set()
    for edge in analyzer.includes:
        if edge.escapes_root:
            diags.append(
                make_diag(
                    "INVD-DIAG-504",
                    technical_details=(
                        f"Active #include '{edge.raw_path}' in '{edge.owner_file}:{edge.line}' "
                        f"escapes above mission root."
                    ),
                )
            )
            continue

        if not edge.is_external and edge.resolved_rel:
            res_low = edge.resolved_rel.lower()
            resolved_includes_lower.add(res_low)
            if archive.get_entry(edge.resolved_rel) is None:
                diags.append(
                    make_diag(
                        "INVD-DIAG-503",
                        technical_details=(
                            f"Local #include '{edge.raw_path}' (resolved '{edge.resolved_rel}') "
                            f"in '{edge.owner_file}:{edge.line}' does not exist in packed PBO."
                        ),
                    )
                )

    # Confirm all 3 Inventory Dumper config hooks are reachable from description.ext.
    required_hooks = (
        "invd\\cfgfunctions.hpp",
        "invd\\ui\\hud.hpp",
        "invd\\ui\\dialogs.hpp",
    )
    for hook in required_hooks:
        if hook not in resolved_includes_lower:
            diags.append(
                make_diag(
                    "INVD-DIAG-503",
                    technical_details=(
                        f"Expected Inventory Dumper hook '{hook}' was not found in "
                        f"packed mission include graph."
                    ),
                )
            )

    # Stage 5 Antistasi `missionGroup` verification gate (INVD-DIAG-507).
    if is_antistasi and expected_mission_group:
        found_group: Optional[str] = None
        for idx, tok in enumerate(analyzer.flattened):
            if (
                tok.kind == "IDENT"
                and tok.value.lower() == "missiongroup"
                and idx + 2 < len(analyzer.flattened)
                and analyzer.flattened[idx + 1].kind == "PUNCT"
                and analyzer.flattened[idx + 1].value == "="
                and analyzer.flattened[idx + 2].kind == "STRING"
            ):
                found_group = analyzer.flattened[idx + 2].value[1:-1].replace('""', '"')
                break

        if found_group != expected_mission_group:
            diags.append(
                make_diag(
                    "INVD-DIAG-507",
                    technical_details=(
                        f"Expected Antistasi missionGroup={expected_mission_group!r}, "
                        f"found {found_group!r} (mode={include_mode.value})."
                    ),
                )
            )

    return diags
