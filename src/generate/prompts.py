"""Prompt templates.

One per intent (current / point_in_time / diff) plus a shared citation and
refusal contract.

Keep them in this file, not inline in answer.py -- prompt changes are an
ablation variable and need to be diffable on their own.
"""

# TODO:
#   SYSTEM, CURRENT, POINT_IN_TIME, DIFF, REFUSAL
