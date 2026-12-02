# Contributing

Set up the project first: see the [README](README.md).

## Make a change

1. Start a branch from the latest `main`:

   ```bash
   git switch main
   git pull --ff-only
   git switch -c feature/short-description
   ```

   Use the branch name from Linear if there is one. Otherwise start it with
   `feature/`, `fix/` or `docs/`.

2. Make your change and run the checks:
   [backend](backend/README.md#tests) or [web](web/README.md#checks).

3. Look over your changes, then commit and push:

   ```bash
   git diff
   git add <files>
   git commit -m "Describe the change"
   git push -u origin HEAD
   ```

4. Open a pull request into `main`. Include the Linear issue, what changed, and how
   you tested it.

5. Wait for CI to pass and for a teammate to review it, then merge.

## Rules

- Never commit `.env` files, passwords, keys, or face photos.
- Commit lockfiles when you change dependencies.
- Commit a migration when you change a database model.
- If you change the setup steps, ask a teammate to try them.

## What CI checks

CI runs on every push. Pull requests into `main` need it to pass.

- **Web:** lint, types, and production build.
- **Backend:** tests, migrations, and database connection.
