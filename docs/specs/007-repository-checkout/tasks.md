# Tasks for spec 007

Each task leaves `just check` passing.

- [x] Project fields for the repository (address, branch, commit, fetched time, error), migration, API validation, the `GITHUB_TOKEN` setting.
- [x] The git client module: fetch a branch's latest state into a folder, tested against a local repository standing in for GitHub.
- [x] The fetch job: queued on save and from the button, daily tick, failure notice, removal.
- [x] Agents: the brief, read access for every role, the read-only rule, the copy tool, isolation between projects.
- [x] Project page: address and branch fields, state of the copy, fetch button.
- [x] Production: the `VMP_GITHUB_TOKEN` secret in the deploy script, git in the image, `.env.example`, `docs/architecture.md`.
