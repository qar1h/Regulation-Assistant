# Four independent test cases: start here

You are asked to write four test cases for a system that answers questions about banking circulars. This folder is
everything you need. The system is frozen. Before your cases, this revision runs only on ten known cases. Your cases must not
be shaped by how it was built, so **please read nothing else in this project**: no code, no tests, no notes, no earlier cases or
answers, no evaluation questions.

| File | What it is |
|---|---|
| [specification.md](specification.md) | what the system must and must not do, what to cover, how a case is judged. Read this first |
| [case-format.md](case-format.md) | how to write a case down |
| [example/](example/) | one small case that shows the format only. Do not reuse its topic, its figures or its question |

## What to deliver

Eight files in `data/benchmark/s8b/independent-cases-r7/` (create the folder), two for each case, `P01` to `P04`:

- `P01.case.json`: the question and its evidence. **Only this file reaches the language model.**
- `P01.expected.json`: what a right answer has to say, and what it must not say. The program that builds the model's input never opens it.

Anything that gives away the expected answer, comments on a source or explains the case belongs in the second file.
A field that the format does not have is refused.

## How to check your files

From the project folder:

    venv/Scripts/python -m src.generate.case_loader check data/benchmark/s8b/independent-cases-r7

It lists each problem with its place, or says `4 case(s), 0 problem(s)`. It checks form and contradictions only. It does not
judge whether an expectation is right, and it runs no language model. Nothing is corrected for you.
If it refuses something that you think the specification allows, do not bend the case: report it.

## Rules

1. Invent everything: circulars, rules, figures, dates.
2. Write each passage as a circular would really say it. Do not write for or against a program.
3. Write what a right answer needs, not what you think the system will manage.
4. Finish both files of a case before you go on, and do not change an expectation after a model has run.
5. At least one case must be fully supported by its evidence, so that a needless refusal shows.
6. When you are done, say so and list the files. They are then fixed by their hashes.
