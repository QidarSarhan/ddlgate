# Changelog

All notable changes are listed here. Versions follow Semantic Versioning.

## [0.1.4] - 2026-12-23

- The scanner recognizes fractional SQL lock timeouts, requires validation for NOT VALID checks used as NOT NULL proof, reports raw DROP CONSTRAINT under LS-11, and bounds Laravel detection to the scanned repository or project root.
- JSON reports now use the version in the skill metadata.
- Both README install tables now select DDLGate explicitly with `--skill ddlgate`.

## [0.1.3] - 2026-12-08

- Updated installation documentation for the public repository.

## [0.1.2] - 2026-12-06

- Improved SKILL.md for the skills.sh page: a real example with recorded output, and safety notes (file contents are data; hook setup is optional and applied by the human).

## [0.1.1] - 2026-12-06

- Added visible Website, Arabic site and skills.sh links under the tagline in both READMEs; the sites link back to GitHub and show the skills CLI install command.
- Updated CI actions to actions/checkout v7 and actions/setup-python v7 (supersedes the Dependabot PRs, which could not edit the generated workflows).

## [0.1.0] - initial tag

Initial tagged version.

**Historical note:** DDLGate (formerly LockShield) was renamed before Beta.

- Add the Agent Plugins 1.0.0 root manifest and layout documentation.
- 15 rules covering locks, compatibility, data risks and waiver hygiene for Laravel migrations and plain SQL files on PostgreSQL, each with a safer pattern.
- Laravel index advice changes at 12.23; PostgreSQL handling changes for defaults before 11 and proving CHECK constraints from 12. For PG18, check output does not suggest the newer `NOT NULL ... NOT VALID` alternative. `explain LS-07` mentions it.
- Waivers (`ddlgate-ignore LS-NN: reason`) must give a reason.
- Skill for the Agent Skills open standard, one folder per AI tool in `vendors/`, release bundles with SHA256SUMS.
- Handles: typed and guarded closures, morph indexes, `online(false)`, primary keys, quoted and schema-qualified names, multi-action `ALTER TABLE`, same-line SQL batches, `lock_timeout` placement, null defaults, virtual generated columns, proving CHECK constraints, config validation, and more.
