---
name: kb-capture
description: List the knowledge of the current session that is worth saving, and write the selected items as notes in the knowledge base vault. Use after a concrete task is complete and verified, or when the user asks to list or save the knowledge of the session.
---

# Knowledge capture

Save the knowledge behind finished work as notes that a person can follow without an AI assistant:
where the information is, what to run, why, how to verify the result, and what went wrong.

The vault is the destination for every task, including a task in another repository (for example `~/pai/ros2`): select the matching project in `work/` or
`personal/`.

## Find the vault

`KB_ROOT` is the vault path. Use `KB_ROOT` from the environment, else from `~/.env.bash`, else
`~/knowledge-base`. `~/.env.bash` also holds passwords, so read only this variable:

```bash
KB_ROOT="${KB_ROOT:-$(bash -c 'source ~/.env.bash >/dev/null 2>&1; printf %s "$KB_ROOT"')}"
KB_ROOT="${KB_ROOT:-$HOME/knowledge-base}"
[ -d "$KB_ROOT/knowledge-base" ] && echo "$KB_ROOT" || echo "vault not found: $KB_ROOT"
```

Load `KB_ROOT` again in each command that uses it, because shell state does not persist between
commands. If the vault is not found, ask the user for the vault path. In this skill, paths such as
`knowledge-base/` and `templates/` are relative to `$KB_ROOT`.

## Folders

| **Location** | **Content** |
|---|---|
| `knowledge-base/` | Knowledge that is not tied to a specific project and is safe to publish. Flat, grouped by the `topic:` property. |
| `<area>/<project>/note/` | Knowledge about the project: what a repository or component is and how the parts fit. |
| `<area>/<project>/howto/` | How a task is done: a procedure that produces something. |
| `<area>/<project>/bug/` | How a bug is debugged and fixed. |
| `<area>/<project>/research/` | An investigation or comparison that leads to a decision, without code. |

- `<area>` is `work` (company internal) or `personal` (the projects of the user). Both areas use the
  same structure.
- Create a folder only when its first note is written.
- If the task belongs to an issue note (`work/<project>/issues/<ticket>.md`), add a link
  from the issue note to the new note.

## Placement rule

1. Remove the board names, paths, repository names, URLs, and person names from the item. If the
   item is still useful, it is general knowledge: put it in `knowledge-base/`, and link to it from
   the project note.
2. Otherwise, put the item in the project folder in `work/` or `personal/`.
3. The vault root is pushed to GitHub and ignores only `work/`. Put company information in `work/`
   only, never in `personal/` or `knowledge-base/`.

## Procedure

### Step 1: List the candidates

Review the session. Select the destination of each item with the placement rule and the checklist
in Step 5. Show a table with one row for each item:

| **#** | **Knowledge** | **Type** | **Destination** | **New or update** |
|---|---|---|---|---|
| 1 | One line about the item | `knowledge`, `note`, `howto`, `bug`, or `research` | Path in the vault | `new` or `update <path>` |

Split a mixed item: put the general part in `knowledge-base/` and the project part in the project
folder, as two rows. If nothing is reusable, say that nothing is reusable and stop. Do not write an
empty note.

### Step 2: Search for existing notes

For every item, search the vault before you fill in the last column:

```bash
grep -rli --exclude-dir=.obsidian --exclude-dir=.git '<keyword>' "$KB_ROOT"
```

If a note covers the subject, mark the item `update <path>`. Do not create a duplicate.

### Step 3: Wait for the selection

Ask the user which items to save. Write nothing before the user selects items. If the user declines,
do not ask again for the same task.

### Step 4: Write the notes

- Use the template of the type in `templates/`: `knowledge.md`, `howto.md`, `bug.md`, or
  `research.md`. A `note` item uses `knowledge.md`. Fill in `topic:` with an existing topic where one
  fits (`grep -rh '^topic:' "$KB_ROOT/knowledge-base" | sort -u`), and `date:` in
  the format `YYYY-MM-DD`.
- Describe how a person does the work, not what Claude did. Give the reason for each step and the
  command that verifies the result.
- Give the sources that are needed to find the information again: the path and line of a file, the
  section of a document, or the search command. Write paths in the area of the note only: a note
  outside `work/` contains no company path.
- Name the file in dash-case: lowercase letters and digits, with words separated by `-`, for
  example `tftp-boot-setup.md`. Write a ticket ID in lowercase, for example `uxpaie-105.md`.
- Link to a general note with `[[file-name|Title]]` instead of copying its content.
- Write in English and follow `~/.claude/rules/technical-writing.md`.

### Step 5: Check the placement

Before you save a file outside `work/`, confirm that its file name, front matter, and content contain
none of these items:

- An internal URL, an IP address, or a board host name.
- An SDK path, a customer path, or a path in a company repository.
- A ticket ID, a colleague name, or an unreleased product detail.

If the file contains one of these items, move that part to a note in `work/`.

### Step 6: Report

List the files that you created or changed. Do not commit: the user reviews and commits the changes.

## Secrets

Never write a secret value in a note. Write the variable name only, for example
`$BOARD_PASSWORD`, and the file that defines it, for example `~/.env.bash`.
