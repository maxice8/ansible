# Repository policy

## Commits

Use [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/) with a required scope:

```text
<type>(<scope>): <description>
```

- Use lowercase types: `feat`, `fix`, `refactor`, `perf`, `docs`, `build`, `ci`, `test`, `chore`, or `revert`.
- Use a service scope (`forgejo`, `traefik`, `backrest`) or task scope (`bootc`, `bootstrap`, `secrets`, `ci`, `repo`).
- Write a short imperative description.
- Keep one concern per commit.
- Mark breaking changes with `!` or a `BREAKING CHANGE:` footer.

## Style and checks

- Use ASD-STE100 for documentation and comments. Write short sentences with stable terms.
- Run `make lint` and `make test` before you commit.
