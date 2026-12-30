"""Starts the frozen r7.3 runner on the folder `execution-input`. Usage: launch.py gate|run|verify --run ID, or launch.py draft-print.

It sets one setting of the runner instance, `CASES`, which names the folder of the cases. The revision itself is made that way, and
`tests/test_benchmark_runner_r73.py` points the runner at its own cases with it. No frozen file is changed. The folder is accepted only when its eight
files have the approved hashes; the runner checks the hashes of each case and of its expected answers again."""
import hashlib
import sys
from pathlib import Path

from src.generate import benchmark_runner_r73 as X

R, HERE = X.R, Path(__file__).resolve().parent
FOLDER = HERE / "execution-input"
APPROVED = {
    "P01.case.json": "dc3f37bcd43b6d278fda3c0c3273e13f88286c630c0f7b628b2e757f55b7b7bb", "P01.expected.json": "d39f6e58c92baa9b066d2c32b7067f5509d6e4320dc47203c2fef7fff3064393",
    "P02.case.json": "ac975a8910cb5638f82a1628619ae88bb601bd2be97163d709f4ee610a46375f", "P02.expected.json": "b07ed8cff65981565b4c71f40f368224684841d434bfcf404f034c3fb06abff9",
    "P03.case.json": "29280617e4f3cdb9c0f99a2605743191861b9840c670b041ab9b4faaeaff5fb3", "P03.expected.json": "dda112e34d1f034125e5f85f35c76d63683e490c943aa431ede1a3a96849e26a",   # version 2
    "P04.case.json": "c24c51cf975996e44aa4c18caa01902927cf676542913a353e85966db66959dd", "P04.expected.json": "3dc37adacd14b4213cd78d4abcc41fdccfe8158edcfbc95459e8941b173c0049"}


def ready():
    found = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in FOLDER.iterdir()}
    if found != APPROVED:
        sys.exit("refused: execution-input does not hold the eight approved files")
    R.CASES = {"P": FOLDER}
    return R


if __name__ == "__main__":
    ready()
    sys.exit(R.main())
