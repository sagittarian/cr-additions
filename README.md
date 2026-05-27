# Cosmic Ray additions

Additional filters and operators for the Cosmic Ray mutation testing framework.

## Opting out of mutation filtering: `# pragma: mutate`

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

`line-ranges` and `definition-regex` are explicit user-selected scopes and
are not affected by this pragma.
