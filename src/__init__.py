"""Any import of `src` locks the real models until the guarded pipeline opens them. See `model_gate.py`."""
from src import model_gate as _model_gate

_model_gate.install()
