"""Part of the benchmark harness: hands its safety functions to the local runtime of S8-C.

    OllamaRuntime(enabled=True, harness=parts())

Nothing outside the harness may depend on the runner (`tests/test_benchmark_runner.py`). So `runtime.py` names no benchmark module
and takes what it needs from its caller. No product code calls this function: switching the model on stays a decision of a person.
"""


def parts():
    """(chat, load, unload, memory and watchdog; environment and preflight; power; token count)"""
    from src.generate import benchmark_generation as BG
    from src.generate import benchmark_monitor as M
    from src.generate import benchmark_runner as BR
    from src.generate import benchmark_runner_r6 as R6R
    return BG, BR, M, R6R._tokens
