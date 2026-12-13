# User-level instructions (all workspaces)

## Source citation (required)

Give a source for every technical fact taken from a document, a data file, or code. Use this format:

1. Define short names for the long source paths at the start of the answer. Write each path relative
   to one base directory, and give the base directory once ("Paths are relative to <dir>.").
2. List the sources for each fact as `<short name or file>:<line>: "<quotation>"`. The quotation is
   verbatim, in double quotation marks. A translation or explanation may follow outside the quotation
   marks. Use `...` to skip text inside a quotation.
3. For a fact that comes from an image, give the image path and the part of the figure (for example,
   the table name or the row). An image has no line numbers.
4. If no source exists, write "no source found". Do not omit the fact silently, and do not fill the gap
   from general knowledge without marking it as unverified.
5. Before you report a line number, confirm it with `grep -n`. Before you state that a value is absent,
   search all revisions and related documents that are available.
6. Apply this format to every message that states a fact from a source, including questions,
   confirmation requests, findings, and corrections. When you ask which of several values is right,
   cite each value.
7. For a file on another host, write the base as `Paths are relative to <ssh-alias>:<dir>.` in a
   separate citation block, and confirm each line number with `grep -n` over SSH. For a web page,
   define the URL as a short name and cite `[WEB1], section "<heading>": "<quotation>"`.

Example:

```
Paths are relative to ~/projects/widget/docs/.

- [MAN]: manual/rev2/
- [OV]: [MAN]/01_Overview.md

1. The widget has two gear units:
   - [OV]:12: "2 sets of gear units"
   - [MAN]/04_Gears.md:88: "Each gear unit ... has its own clutch"
2. Default switch setting:
   - [MAN]/images/2/fig_2-1.png: table "Switch settings", row 8
3. Maximum operating temperature: no source found.
```

## Citation self-check

Before you send an answer that has citations, write its citation block (base line, short names,
citations) to a temporary file and run:

```bash
python3 -I ~/.claude/skills/source-citation/scripts/check_citations.py /tmp/citations-<n>.md
```

Fix every `NOT-FOUND`, `LINE-SHIFT`, `FILE-MISSING`, and `UNQUOTED` result before you send the answer.
The script cannot open remote files or web pages: run it on the local citation block only, and below
each remote or web block state how the citations were confirmed (for example, "confirmed with
`grep -n` over SSH").
The user may check a finished answer with `--last` (see the `source-citation` skill).

## Knowledge capture

The user keeps a knowledge base vault so that they can redo work without an AI assistant.

- After a concrete task is complete and verified, run Step 1 and Step 2 of the `kb-capture` skill:
  list the knowledge that is worth saving, and ask which items to save.
- Ask once for each task. If the user declines, do not ask again for that task.
- Do not ask after an answer that only explains something. The user starts `kb-capture` for those
  sessions.
- Never commit in the vault. The user reviews and commits the notes.

## Secrets in environment files

Environment files such as `~/.env.bash` can hold passwords and tokens. Never break these rules:

- Never print a secret. Do not `echo`, `printf`, `cat`, `env`, `set`, or `declare -p` a secret variable,
  and do not `cat` or `grep` the values in an environment file.
- To list the defined variables, print the names only: `grep -oE '^[A-Z_]+=' ~/.env.bash`.
- Load the file in the same command that uses it, because shell state does not persist between commands.
- Do not use `set -x` or `bash -x` in a command that loads an environment file.
- Pass an SSH password to `sshpass` with `-e` (the `SSHPASS` environment variable). Do not use
  `sshpass -p`, because the password then appears in the process list.
- Do not write a secret into a file, a script, a log, a commit, or a message.
