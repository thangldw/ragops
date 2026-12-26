---
name: check-answer
description: Check whether a summary, draft or AI answer is backed by the documents it is based on, sentence by sentence. Use when someone asks to verify, fact-check against a file, or find unsupported or wrong details in an answer and has the source text, or wants to see or try how this works. Text pasted in the chat is enough. Not for checking facts against the web.
---

# Check an answer against its sources

## Start with what the user has

- Text pasted in the chat is enough. Do not ask for files.
- One of the two texts is missing: ask only for that one, and say that a paragraph is enough.
- Both are missing, or the user wants to see how it works: show the example straight away, label it "Example", then ask them to paste an answer and its source. Never present an example as a result about their text.

The example is in `references/example/`: run the script on `answer.txt` and `source.txt` there. It finds one wrong detail: the answer says the battery lasts 14 hours and the source says 11.

## Check

1. Save the answer, unchanged, as a UTF-8 text file. Save each source as its own UTF-8 text file, copying the text exactly; extract text from PDF or Word files first. Do not summarize a source.
2. From this skill directory run `python3 scripts/check_answer.py --answer ANSWER.txt --source SOURCE.txt` and repeat `--source` for more files. Add `--format json` for every sentence and its closest passage. It needs Python 3.11+, no packages and no network.
3. Exit code `0` means no conflict was found and `2` means at least one sentence conflicts with its closest passage. Other codes are errors.

If the script cannot run here, for example without Python 3.11, do not stop and do not ask for an installation. Compare each sentence with the sources yourself, use the same report, and say that you read the texts without the tool.

## Read the result

- `different_detail`: a number, name or identifier is not in the closest passage.
- `conflict`: negation or an opposite term suggests the passage says the reverse.
- `not_found`: no passage has close enough wording. This is often a correct paraphrase, so compare it with the sources yourself before calling it unsupported.

## Report

Lead with the sentences that need changes. For each, quote the sentence, quote the closest passage with its file name, and say what differs. Keep your own reading separate from the tool's result. State that the check compares wording and does not prove that the sources are right. Offer a corrected answer based only on the sources, and check it again if the user wants it.
