# Cosmic Ray additions

Additional filters and operators for the Cosmic Ray mutation testing framework.

## Opting out of mutation filtering

Any mutation can be opted out of FILTERS-registered filters using one of two
approaches:

### Python comment opt-out: `# pragma: mutate`

Any source line that ends with a Python comment containing `pragma: mutate`
is kept by every FILTERS-registered filter:

```python
result = x == y  # pragma: mutate
```

Mutations whose start position falls on such a line remain runnable without
consulting the filter's predicate.  This applies uniformly to all filters
that use the shared `apply_mutation_filter` helper (currently
`top-level`, `keyword-only`, `logging`, `enum-comparison`,
`literal-comparison`, `type-annotation-bitor`, and `spor`).

Only real Python comments are recognised.  A string that contains the text
`# pragma: mutate` does not trigger the opt-out:

```python
msg = "# pragma: mutate"   # this line is NOT opted out
msg = "skipped"  # pragma: mutate  # this line IS opted out
```

### Spor anchor opt-out: `{"mutate": true}`

Mutations whose byte range is fully covered by a spor anchor with
`metadata: {"mutate": true}` are also kept by all FILTERS-registered
filters:

```python
# .spor anchor:
# {"anchor": {"file_path": "example.py", "metadata": {"mutate": true},
#             "context": {"offset": 42, "topic": "x = 1"}}}
```

This approach allows marking code regions for opt-out using external
spor annotations rather than inline comments, useful for large blocks
or when comments are not practical.

### Scope

Both opt-out approaches apply uniformly across `_apply_mutation_filter`-based
filters. They do not affect `line-ranges` and `definition-regex`, which are
explicit user-selected scopes.

`line-ranges` narrows only the files it names: a file with no `--line-range`
spec is left untouched, even when other files are restricted.
