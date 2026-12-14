"""Generate the 250 evaluation questions from graph edges.

Every "B replaced A on date D" edge yields three questions automatically:
    trap          a current-rule question where A looks like a great match
    point_in_time what was the rule on a date between A and D
    diff          what changed about this between A and B

Target mix (CLAUDE.md section 11):
    80 trap, 60 point-in-time, 40 diff, 50 control, 20 unanswerable

LLM drafts, human verifies each one. Verification is fast because the graph
already knows the answer. Record who verified what and when -- interviewers
care about the method more than the score.

Unanswerable questions must be plausible and NOT in the corpus.
"""

# TODO(phase 4):
#   from_edge(edge) -> list[Question]
#   controls(chunks) -> list[Question]
#   write data/eval/questions.jsonl with expected chunk ids and answer keys
