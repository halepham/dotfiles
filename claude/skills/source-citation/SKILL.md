---
name: source-citation
description: Check that quoted source citations (file:line "quote") are real. Use before sending an answer that cites documents or code, or when the user asks to verify the citations of an answer.
---

# Source citation check

`scripts/check_citations.py` (relative to this skill's base directory) reads an answer, finds each
citation, opens the cited file, and confirms the quotation is there.

## Citation format it reads

```
Paths are relative to $SOME_ROOT/docs/.

- [MAN]: manual/
- [OV]: [MAN]/01_Overview (Overview).md

1. Fact:
   - [OV]:284: "verbatim quotation"
   - [MAN]/02_Interface...md:238: "start of quote ... end of quote"
   - [MAN]/images/1/fig_1.png, row 8: "Reserved"
   - `src/setup.rst:46`: "a workspace file"
2. Other fact: no source found.
```

- Short names `- [NAME]: path` may refer to other short names. A trailing `(comment)` is ignored.
- `...` inside a quotation skips text; the parts must appear in order. `...` inside a file name is a glob.
- Line ranges `:12-15` and several quotations on one line are accepted.
- `$VAR` and `~` in paths are expanded from the environment, then from the env file
  (`--env-file`, default `$CHECK_CITATIONS_ENV_FILE` or `~/.env.bash`). Only the referenced variable
  is read; no value is printed.
- A bare workspace file name is searched under the working directory.

## Where citations are required

- Cite every fact from a document, data file, or code, including facts inside a question, a
  confirmation request, a finding, or a correction to the user. A question such as "Which value is
  right?" lists each conflicting value with its own citation, so the user can open the exact
  location.
- An image citation gives the image path and the part of the figure (card, table, row, or line of
  text in the figure) and quotes the text of that part.
- A search with no result is written as "no source found", with the places searched.

## Sources the script cannot open

Use the same format for a file on another host or a web page, so the user can check it by hand.

- Remote host: put the host in the base line, `Paths are relative to <ssh-alias>:<dir>.`, and keep a
  separate citation block for each base. Confirm each line number with `grep -n` over SSH before
  you report it.
- Web page: define the URL as a short name, `- [WEB1]: https://example.com/page`, and cite
  `[WEB1], section "<heading>": "verbatim quotation"`. A web page has no stable line numbers.
- Below the block, state that the script cannot check these citations and how they were confirmed
  (for example, "confirmed with `grep -n` over SSH"). Run the script on the local block only.

## Run

```bash
python3 -I scripts/check_citations.py answer.md          # a saved answer
python3 -I scripts/check_citations.py - < answer.md      # stdin
python3 -I scripts/check_citations.py --last             # last finished answer of this project's session
```

Options: `--base DIR` (override the base), `--cwd DIR` (workspace for bare file refs; with `--last`
the session's working directory is used), `--window N` (default 3 lines), `--transcript FILE`.

## Results

| Status | Meaning |
|---|---|
| `OK` | quotation found within ±window lines |
| `LINE-SHIFT` | quotation found, but at another line (shown after `->`) |
| `NOT-FOUND` | quotation not in the file: wrong, paraphrased, or the file changed |
| `FILE-MISSING` | file or `$VARIABLE` not found |
| `AMBIGUOUS` | a truncated name matches several files |
| `UNQUOTED` | no quotation marks; the content was not checked |
| `IMAGE` | image cited; only its existence was checked |
| `NO-SOURCE` | items marked "no source found" (counted) |

Exit code 1 if any `NOT-FOUND` or `FILE-MISSING`, else 0. Exit code 2 for input errors.

## Self-check before sending an answer

1. Write the citation block of the draft (base line, short names, citations) to `/tmp/citations-<n>.md`.
2. Run the script on it.
3. Fix every `NOT-FOUND`, `LINE-SHIFT`, `FILE-MISSING`, and `UNQUOTED` (add the verbatim quotation).
4. Send the answer. The user can run `--last` afterwards. `--last` reads only finished assistant text,
   so it cannot check an answer that is still being written.
