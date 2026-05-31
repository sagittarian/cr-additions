"""MutateRegexLiteral: perturb regex patterns inside re.* call string literals."""

import re as _re
from collections.abc import Callable, Iterator

import parso.python.tree as pt
import parso.tree as t
from cosmic_ray.operators.operator import Example, Operator

# re functions that take a pattern string as their first positional argument
_RE_FUNCTIONS: frozenset[str] = frozenset(
    {
        "compile",
        "search",
        "match",
        "fullmatch",
        "findall",
        "finditer",
        "sub",
        "subn",
        "split",
    }
)

# Ordered list of mutation family names — one operator class per family
_RE_FAMILIES: list[str] = [
    "QuantifierStarPlus",
    "QuantifierPlusOptional",
    "QuantifierOptionalStar",
    "QuantifierLazyToGreedy",
    "CharClassFlipW",
    "CharClassFlipS",
    "CharClassFlipD",
    "CharClassFlipB",
    "CustomClassNegate",
    "AnchorDrop",
    "AlternationDrop",
    "GroupTypeSwap",
]
"""Factory generates one class per family for granular enable/disable in CR config."""

# Structural constants for AST child-count checks
_DOT_TRAILER_CHILDREN = 2
"""Children in a '.func' trailer: [Operator('.'), Name('func')]."""

_RE_CALL_MIN_CHILDREN = 3
"""Min children in atom_expr for re.func(...): Name, dot-trailer, call-trailer."""

_BARE_CALL_MIN_CHILDREN = 2
"""Min children in atom_expr for bare func(...): Name, call-trailer."""

_IMPORT_FROM_MIN_CHILDREN = 4
"""Min children in ImportFrom: 'from', module, 'import', names."""

# ── String literal parsing ───────────────────────────────────────────────────


def _is_triple_quoted(value: str, prefix_end: int) -> bool:
    """Return True if the string literal uses triple-quote style."""
    rest = value[prefix_end:]
    return rest.startswith(('"""', "'''"))


def _parse_string_literal(value: str) -> tuple[str, bool, str, str] | None:
    r"""
    Parse a string literal into (prefix, is_raw, quote_char, content).

    Returns None for f-strings, triple-quoted strings, or malformed values.
    Content is the raw source text between the quote characters.
    """
    i = 0
    while i < len(value) and value[i] in "bBrRuU":
        i += 1
    prefix = value[:i]
    if any(c in prefix for c in "fF"):
        return None  # pragma: no cover  # parso gives PythonNode for f-strings
    if _is_triple_quoted(value, i):
        return None
    if i >= len(value) or value[i] not in ('"', "'"):
        return None  # pragma: no cover  # parso never produces malformed literals
    is_raw = any(c in prefix for c in "rR")
    quote = value[i]
    content = value[i + 1 : -1]
    return prefix, is_raw, quote, content


def _is_valid_regex(content: str) -> bool:
    """Return True if the raw string content compiles as a valid regex pattern."""
    try:
        _re.compile(content)
        return True
    except _re.error:
        return False


# ── Call-site detection ──────────────────────────────────────────────────────


def _is_call_trailer(node: t.NodeOrLeaf) -> bool:
    """Return True if node is a call trailer of the form '(...)'."""
    if not (isinstance(node, pt.PythonNode) and node.type == "trailer"):
        return False  # pragma: no cover  # callers already check isinstance
    ch = node.children
    return bool(ch) and isinstance(ch[0], pt.Operator) and ch[0].value == "("


def _is_dot_trailer_for_re(node: t.NodeOrLeaf) -> bool:
    """Return True if node is '.func' where func is a re-module function."""
    if not (isinstance(node, pt.PythonNode) and node.type == "trailer"):
        return False  # pragma: no cover  # caller checks atom_expr structure first
    ch = node.children
    return (
        len(ch) == _DOT_TRAILER_CHILDREN
        and isinstance(ch[0], pt.Operator)
        and ch[0].value == "."
        and isinstance(ch[1], pt.Name)
        and ch[1].value in _RE_FUNCTIONS
    )


def _is_re_qualified_call(atom_expr: pt.PythonNode) -> bool:
    """Return True if atom_expr represents a re.func(...) call."""
    ch = atom_expr.children
    return (
        len(ch) >= _RE_CALL_MIN_CHILDREN
        and isinstance(ch[0], pt.Name)
        and ch[0].value == "re"
        and _is_dot_trailer_for_re(ch[1])
        and _is_call_trailer(ch[2])
    )


def _is_bare_re_call(atom_expr: pt.PythonNode, imported: frozenset[str]) -> bool:
    """Return True if atom_expr is func(...) where func was imported from re."""
    ch = atom_expr.children
    return (
        len(ch) >= _BARE_CALL_MIN_CHILDREN
        and isinstance(ch[0], pt.Name)
        and ch[0].value in imported
        and _is_call_trailer(ch[1])
    )


def _get_call_trailer(string_node: pt.String) -> pt.PythonNode | None:
    """
    Return the enclosing call trailer if string_node is its first positional arg.

    Handles both single-arg calls (string directly inside trailer) and multi-arg
    calls (string as first child of arglist inside trailer).
    """
    parent = string_node.parent
    if parent is None:
        return None  # pragma: no cover  # every String in a parsed module has a parent
    if isinstance(parent, pt.PythonNode) and parent.type == "arglist":
        if parent.children[0] is not string_node:
            return None  # not the first positional argument
        parent = parent.parent
        if parent is None:
            return None  # pragma: no cover
    if not (isinstance(parent, pt.PythonNode) and _is_call_trailer(parent)):
        return None
    return parent


def _get_module(node: t.NodeOrLeaf) -> pt.Module | None:
    """Traverse parent links upward to find the enclosing Module node."""
    current: t.NodeOrLeaf | None = node
    while current is not None:
        if isinstance(current, pt.Module):
            return current
        current = current.parent
    return None  # pragma: no cover  # every parso tree has a Module root


def _is_from_re_import(import_node: pt.ImportFrom) -> bool:
    """Return True if import_node is a 'from re import ...' statement."""
    ch = import_node.children
    if len(ch) < _IMPORT_FROM_MIN_CHILDREN:
        return False  # pragma: no cover  # from...import always has ≥4 children
    return isinstance(ch[1], pt.Name) and ch[1].value == "re"


def _add_multi_re_import_names(imported: pt.PythonNode, names: set[str]) -> None:
    """Collect re function names from a multi-name import_as_names node."""
    for item in imported.children:
        if isinstance(item, pt.Name) and item.value in _RE_FUNCTIONS:
            names.add(item.value)


def _add_re_import_names(import_node: pt.ImportFrom, names: set[str]) -> None:
    """Collect function names from a 'from re import ...' statement."""
    if not _is_from_re_import(import_node):
        return
    imported = import_node.children[3]
    if isinstance(imported, pt.Name) and imported.value in _RE_FUNCTIONS:
        names.add(imported.value)
    elif isinstance(imported, pt.PythonNode) and imported.type == "import_as_names":
        _add_multi_re_import_names(imported, names)


def _collect_imported_re_names(module: pt.Module) -> frozenset[str]:
    """Return re-function names imported via 'from re import ...' at module level."""
    names: set[str] = set()
    for child in module.children:
        if isinstance(child, pt.PythonNode) and child.type == "simple_stmt":
            for item in child.children:
                if isinstance(item, pt.ImportFrom):
                    _add_re_import_names(item, names)
    return frozenset(names)


def _get_re_pattern_string(node: t.NodeOrLeaf) -> pt.String | None:
    """Return node if it is a string literal in the first position of a re.* call."""
    if not isinstance(node, pt.String):
        return None
    call_trailer = _get_call_trailer(node)
    if call_trailer is None:
        return None
    atom_expr = call_trailer.parent
    if not isinstance(atom_expr, pt.PythonNode):
        return None  # pragma: no cover  # call_trailer parent is always an atom_expr
    if _is_re_qualified_call(atom_expr):
        return node
    module = _get_module(node)
    if module is None:
        return None  # pragma: no cover
    imported = _collect_imported_re_names(module)
    return node if _is_bare_re_call(atom_expr, imported) else None


# ── Pattern scanners (operate on raw content between quotes) ─────────────────

# Type alias for a finder function bound to a specific is_raw value
_BoundFinder = Callable[[str], list[tuple[int, int, str, str]]]

# Type alias for a factory that takes is_raw and returns a bound finder
_FinderFactory = Callable[[bool], _BoundFinder]


def _outside_class_iter(content: str) -> Iterator[tuple[int, str]]:
    r"""
    Yield (pos, token) for each token outside character classes.

    Tokens are single characters for most elements, or 2-character strings for
    escape sequences such as '\w'. Characters inside [...] are skipped.
    """
    in_class = False
    i = 0
    while i < len(content):
        c = content[i]
        if c == "\\":
            tok = content[i : i + 2]
            if not in_class:
                yield i, tok
            i += 2 if i + 1 < len(content) else 1
            continue
        if in_class:
            in_class = c != "]"
            i += 1
            continue
        if c == "[":
            in_class = True
            i += 1
            continue
        yield i, c
        i += 1


def _find_star_or_plus(content: str) -> list[tuple[int, int, str, str]]:
    """Find * and + quantifiers outside character classes; yield swap mutations."""
    found = []
    for pos, tok in _outside_class_iter(content):
        if tok == "*":
            found.append((pos, pos + 1, "*", "+"))
        elif tok == "+":
            found.append((pos, pos + 1, "+", "*"))
    return found


def _find_plus(content: str) -> list[tuple[int, int, str, str]]:
    """Find + quantifiers outside character classes for + → ? mutation."""
    return [
        (pos, pos + 1, "+", "?")
        for pos, tok in _outside_class_iter(content)
        if tok == "+"
    ]


def _find_standalone_optional(content: str) -> list[tuple[int, int, str, str]]:
    """Find standalone ? quantifiers (not lazy modifiers) outside character classes."""
    found = []
    prev_was_q = False
    for pos, tok in _outside_class_iter(content):
        if tok == "?":
            if prev_was_q:
                prev_was_q = False  # lazy modifier — skip
            else:
                found.append((pos, pos + 1, "?", "*"))
                prev_was_q = True
        else:
            prev_was_q = tok in ("*", "+")
    return found


def _find_lazy_star(content: str) -> list[tuple[int, int, str, str]]:
    r"""Find *? (lazy star) sequences outside character classes for \to * mutation."""
    found = []
    prev_star_pos: int | None = None
    for pos, tok in _outside_class_iter(content):
        if tok == "*":
            prev_star_pos = pos
        elif tok == "?" and prev_star_pos == pos - 1:
            found.append((prev_star_pos, pos + 1, "*?", "*"))
            prev_star_pos = None
        else:
            prev_star_pos = None
    return found


def _flip_escape(nxt: str, lower: str, upper: str) -> str | None:
    """Return the case-flipped escape letter if nxt matches, else None."""
    if nxt == lower:
        return upper
    if nxt == upper:
        return lower
    return None


def _check_doubled_escape(
    content: str, i: int, lower: str, upper: str
) -> tuple[tuple[int, int, str, str], int] | None:
    """Check for a doubled-backslash escape at position i in a non-raw string."""
    nxt2 = content[i + 2 : i + 3]
    flipped = _flip_escape(nxt2, lower, upper)
    if flipped is None:
        return None
    return (i, i + 3, f"\\\\{nxt2}", f"\\\\{flipped}"), i + 3


def _find_escape_positions(
    content: str, lower: str, *, is_raw: bool
) -> list[tuple[int, int, str, str]]:
    r"""
    Find \\lower and \\UPPER regex escapes in raw content, yielding flip mutations.

    For non-raw strings, also matches doubled-backslash forms (\\lower in source).
    """
    upper = lower.upper()
    found = []
    i = 0
    while i < len(content):
        if content[i] != "\\":
            i += 1
            continue
        nxt1 = content[i + 1 : i + 2]
        if nxt1 == "\\" and not is_raw:
            result = _check_doubled_escape(content, i, lower, upper)
            if result:
                found.append(result[0])
                i = result[1]
            else:
                i += 2
        else:
            flipped = _flip_escape(nxt1, lower, upper)
            if flipped:
                found.append((i, i + 2, f"\\{nxt1}", f"\\{flipped}"))
                i += 2
            else:
                i += 2 if nxt1 else 1
    return found


def _find_char_class_open(content: str) -> list[tuple[int, int, str, str]]:
    """Find character-class openings to add or remove a ^ negation."""
    found = []
    in_class = False
    i = 0
    while i < len(content):
        c = content[i]
        if c == "\\":
            i += 2
            continue
        if in_class:
            in_class = c != "]"
            i += 1
            continue
        if c == "[":
            in_class = True
            if content[i + 1 : i + 2] == "^":
                found.append((i, i + 2, "[^", "["))  # remove negation
            else:
                found.append((i, i + 1, "[", "[^"))  # add negation
        i += 1
    return found


def _find_anchors(content: str) -> list[tuple[int, int, str, str]]:
    r"""Find leading ^ or \A and trailing $ or \Z anchors to drop."""
    found: list[tuple[int, int, str, str]] = []
    if content.startswith("^"):
        found.append((0, 1, "^", ""))
    elif content.startswith("\\A"):
        found.append((0, 2, "\\A", ""))
    if content.endswith("$"):
        found.append((len(content) - 1, len(content), "$", ""))
    elif content.endswith("\\Z"):
        found.append((len(content) - 2, len(content), "\\Z", ""))
    return found


def _update_nesting(c: str, depth: int) -> int:
    """Return updated group nesting depth after character c."""
    if c == "(":
        return depth + 1
    if c == ")":
        return depth - 1
    return depth


def _find_top_level_pipes(content: str) -> list[int]:
    """Find positions of top-level | (outside character classes and groups)."""
    pipes: list[int] = []
    in_class = False
    depth = 0
    i = 0
    while i < len(content):
        c = content[i]
        if c == "\\":
            i += 2
            continue
        if in_class:
            in_class = c != "]"
            i += 1
            continue
        if c == "[":
            in_class = True
        elif c == "|":
            if depth == 0:
                pipes.append(i)
        else:
            depth = _update_nesting(c, depth)
        i += 1
    return pipes


def _split_by_pipes(content: str, pipes: list[int]) -> list[str]:
    """Split content into alternatives at the given pipe positions."""
    starts = [0] + [p + 1 for p in pipes]
    ends = [*pipes, len(content)]
    return [content[s:e] for s, e in zip(starts, ends, strict=True)]


def _find_alternation_drop(content: str) -> list[tuple[int, int, str, str]]:
    """Find alternation drop mutations: one per top-level | alternative."""
    pipes = _find_top_level_pipes(content)
    if not pipes:
        return []
    alts = _split_by_pipes(content, pipes)
    return [
        (0, len(content), content, "|".join(alts[:k] + alts[k + 1 :]))
        for k in range(len(alts))
    ]


def _classify_group_open(content: str, i: int) -> tuple[int, str]:
    """Return (end_pos, kind) for a group opening at position i."""
    nxt = content[i + 1 : i + 3]
    if nxt.startswith("?:"):
        return i + 3, "nc"
    if nxt.startswith("?"):
        return i + 2, "special"
    return i + 1, "capturing"


def _process_group(content: str, i: int, found: list[tuple[int, int, str, str]]) -> int:
    """
    Process a group opening at position i.

    Appends a mutation for capturing ↔ non-capturing groups to found and
    returns the position after the opening token.
    """
    end_pos, kind = _classify_group_open(content, i)
    if kind == "nc":
        found.append((i, end_pos, "(?:", "("))  # non-capturing → capturing
    elif kind == "capturing":
        found.append((i, end_pos, "(", "(?:"))  # capturing → non-capturing
    return end_pos


def _find_groups(content: str) -> list[tuple[int, int, str, str]]:
    """Find capturing (...) and non-capturing (?:...) group openings to swap."""
    found: list[tuple[int, int, str, str]] = []
    in_class = False
    i = 0
    while i < len(content):
        c = content[i]
        if c == "\\":
            i += 2
            continue
        if in_class:
            in_class = c != "]"
            i += 1
            continue
        if c == "[":
            in_class = True
            i += 1
            continue
        if c == "(":
            i = _process_group(content, i, found)
            continue
        i += 1
    return found


# ── Mutation application ─────────────────────────────────────────────────────


def _get_mutations(
    string_node: pt.String,
    factory: _FinderFactory,
) -> list[tuple[int, int, str, str]]:
    """Return all available mutations for string_node using the given finder factory."""
    lit = _parse_string_literal(string_node.value)
    if lit is None:
        return []
    _prefix, is_raw, _quote, content = lit
    if not _is_valid_regex(content):
        return []
    finder = factory(is_raw)
    return finder(content)


def _apply_mutation(
    string_node: pt.String, mutation: tuple[int, int, str, str]
) -> None:
    """Apply a single (start, end, old, new) mutation to the string node in-place."""
    start, end, _old, new = mutation
    lit = _parse_string_literal(string_node.value)
    if lit is None:
        return  # pragma: no cover
    prefix, _is_raw, quote, content = lit
    new_content = content[:start] + new + content[end:]
    string_node.value = f"{prefix}{quote}{new_content}{quote}"


# ── Operator factory ─────────────────────────────────────────────────────────

# Pre/post mutation code for the examples() method of each generated class
_FAMILY_EXAMPLES: dict[str, tuple[str, str]] = {
    "QuantifierStarPlus": ("re.search(r'a*', s)\n", "re.search(r'a+', s)\n"),
    "QuantifierPlusOptional": ("re.search(r'a+', s)\n", "re.search(r'a?', s)\n"),
    "QuantifierOptionalStar": ("re.search(r'a?', s)\n", "re.search(r'a*', s)\n"),
    "QuantifierLazyToGreedy": ("re.search(r'a*?', s)\n", "re.search(r'a*', s)\n"),
    "CharClassFlipW": ("re.search(r'\\w+', s)\n", "re.search(r'\\W+', s)\n"),
    "CharClassFlipS": ("re.search(r'\\s+', s)\n", "re.search(r'\\S+', s)\n"),
    "CharClassFlipD": ("re.search(r'\\d+', s)\n", "re.search(r'\\D+', s)\n"),
    "CharClassFlipB": (
        "re.search(r'\\bword\\b', s)\n",
        "re.search(r'\\Bword\\b', s)\n",
    ),
    "CustomClassNegate": ("re.search(r'[abc]', s)\n", "re.search(r'[^abc]', s)\n"),
    "AnchorDrop": ("re.search(r'^foo', s)\n", "re.search(r'foo', s)\n"),
    "AlternationDrop": ("re.search(r'foo|bar', s)\n", "re.search(r'bar', s)\n"),
    "GroupTypeSwap": ("re.search(r'(foo)', s)\n", "re.search(r'(?:foo)', s)\n"),
}

# Factory function for each mutation family.
# Each factory takes is_raw (bool) and returns a finder bound to that context.
_FAMILY_FINDER_FACTORIES: dict[str, _FinderFactory] = {
    "QuantifierStarPlus": lambda _: _find_star_or_plus,
    "QuantifierPlusOptional": lambda _: _find_plus,
    "QuantifierOptionalStar": lambda _: _find_standalone_optional,
    "QuantifierLazyToGreedy": lambda _: _find_lazy_star,
    "CharClassFlipW": lambda r: lambda c: _find_escape_positions(c, "w", is_raw=r),
    "CharClassFlipS": lambda r: lambda c: _find_escape_positions(c, "s", is_raw=r),
    "CharClassFlipD": lambda r: lambda c: _find_escape_positions(c, "d", is_raw=r),
    "CharClassFlipB": lambda r: lambda c: _find_escape_positions(c, "b", is_raw=r),
    "CustomClassNegate": lambda _: _find_char_class_open,
    "AnchorDrop": lambda _: _find_anchors,
    "AlternationDrop": lambda _: _find_alternation_drop,
    "GroupTypeSwap": lambda _: _find_groups,
}


def _yield_mutation_positions(
    node: t.NodeOrLeaf, factory: _FinderFactory
) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
    """Yield mutation positions for all applicable mutations at node."""
    string_node = _get_re_pattern_string(node)
    if string_node is None:
        return
    for _ in _get_mutations(string_node, factory):
        yield (string_node.start_pos, string_node.end_pos)


def _apply_indexed_mutation(
    node: t.NodeOrLeaf, index: int, factory: _FinderFactory
) -> t.NodeOrLeaf:
    """Apply the index-th mutation to the regex pattern in node."""
    string_node = _get_re_pattern_string(node)
    if string_node is None:
        return node  # pragma: no cover  # mutation_positions guards this
    mutations = _get_mutations(string_node, factory)
    if index < len(mutations):
        _apply_mutation(string_node, mutations[index])
    return node


def _create_regex_op(family: str) -> type:
    """
    Create and return a ``MutateRegexLiteral_{family}`` operator class.

    The generated class targets string literal patterns passed to re.* functions,
    applying the family-specific mutation at each valid position in the pattern.
    """
    factory = _FAMILY_FINDER_FACTORIES[family]
    pre, post = _FAMILY_EXAMPLES[family]
    class_name = f"MutateRegexLiteral_{family}"
    docstring = f"Perturb regex patterns using the {family!r} mutation strategy."

    class MutateRegexLiteral(Operator):  # type: ignore[misc]  # cosmic_ray is untyped
        __doc__ = docstring

        def mutation_positions(
            self, node: t.NodeOrLeaf
        ) -> Iterator[tuple[tuple[int, int], tuple[int, int]]]:
            """Yield one position per applicable mutation in the regex pattern."""
            return _yield_mutation_positions(node, factory)

        def mutate(self, node: t.NodeOrLeaf, index: int) -> t.NodeOrLeaf:
            """Apply the index-th mutation to the pattern string literal."""
            return _apply_indexed_mutation(node, index, factory)

        @classmethod
        def examples(cls) -> tuple[Example, ...]:
            """Return example mutations for documentation and testing."""
            return (Example(pre, post),)

    MutateRegexLiteral.__name__ = class_name
    MutateRegexLiteral.__qualname__ = class_name
    return MutateRegexLiteral


def _generate_all_regex_ops() -> dict[str, type]:
    """Return a dict of all MutateRegexLiteral classes keyed by class name."""
    return {
        f"MutateRegexLiteral_{family}": _create_regex_op(family)
        for family in _RE_FAMILIES
    }
