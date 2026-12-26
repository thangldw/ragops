---
name: check-answer
description: Check whether a summary, draft or AI answer is backed by the documents it is based on, sentence by sentence. Use when someone asks to verify, fact-check against a file, or find unsupported or wrong details in an answer and has the source text, or wants to see or try how this works. Text pasted in the chat is enough. Not for checking facts against the web.
---

# Check an answer against its sources

## Start with what the user has

- Text pasted in the chat is enough. Do not ask for files.
- One of the two texts is missing: ask only for that one, and say that a paragraph is enough.
- Both are missing, or the user wants to see how it works: show the example straight away, label it "Example", then ask them to paste an answer and its source. Never present an example as a result about their text.

Example, no tool needed. Answer: "The Atlas X2 battery lasts 14 hours. It weighs 1.2 kg." Source: "The Atlas X2 battery lasts 11 hours. The Atlas X2 weighs 1.2 kg." Result: the weight matches; the battery life is wrong, because the source says 11 hours.

## Check

1. Save the answer, unchanged, as a UTF-8 text file. Save each source as its own UTF-8 text file, copying the text exactly; extract text from PDF or Word files first. Do not summarize a source.
2. Run `ragops check-answer --answer ANSWER.txt --source SOURCE.txt` and repeat `--source` for more files. Add `--format json` for every sentence and its closest passage. It needs the `ragops` command-line tool, version 2.8.0 or later, which this plugin does not bundle: `pip install ragops` (Python 3.11+; see https://pypi.org/project/ragops/). If it is missing, check by reading as described below, and mention the tool only after the user has a result.
3. Exit code `0` means no conflict was found and `2` means at least one sentence conflicts with its closest passage. Other codes are errors.

If the script cannot run here, for example without Python 3.11, do not stop and do not ask for an installation. Compare each sentence with the sources yourself, use the same report, and say that you read the texts without the tool.

## Read the result

- `different_detail`: a number, name or identifier is not in the closest passage.
- `conflict`: negation or an opposite term suggests the passage says the reverse.
- `not_found`: no passage has close enough wording. This is often a correct paraphrase, so compare it with the sources yourself before calling it unsupported.

## Report

Lead with the sentences that need changes. For each, quote the sentence, quote the closest passage with its file name, and say what differs. Keep your own reading separate from the tool's result. State that the check compares wording and does not prove that the sources are right. Offer a corrected answer based only on the sources, and check it again if the user wants it.
