---
name: check-answer
description: Check whether a summary, draft or AI answer is backed by the documents it is based on, sentence by sentence. Use when someone asks to verify, fact-check against a file, or find unsupported or wrong details in an answer and has the source text. Not for checking facts against the web.
---

# Check an answer against its sources

1. Save the answer, unchanged, as a UTF-8 text file. Save each source as its own UTF-8 text file, copying the text exactly; extract text from PDF or Word files first. Do not summarize a source.
2. Run `ragops check-answer --answer ANSWER.txt --source SOURCE.txt` and repeat `--source` for more files. Add `--format json` for every sentence and its closest passage. It needs the `ragops` command-line tool, version 2.8.0 or later, which this plugin does not bundle: `pip install ragops` (Python 3.11+; see https://pypi.org/project/ragops/). If it is missing, tell the user and ask before installing anything.
3. Exit code `0` means no conflict was found and `2` means at least one sentence conflicts with its closest passage. Other codes are errors.

## Read the result

- `different_detail`: a number, name or identifier is not in the closest passage.
- `conflict`: negation or an opposite term suggests the passage says the reverse.
- `not_found`: no passage has close enough wording. This is often a correct paraphrase, so compare it with the sources yourself before calling it unsupported.

## Report

Lead with the sentences that need changes. For each, quote the sentence, quote the closest passage with its file name, and say what differs. Keep your own reading separate from the tool's result. State that the check compares wording and does not prove that the sources are right. Offer a corrected answer based only on the sources, and check it again if the user wants it.
