"""Path bridge so `import qfrf...` works in src-layout without installation."""

from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SRC_PKG = _HERE.parent / "src" / "qfrf"
if _SRC_PKG.exists():
    __path__.append(str(_SRC_PKG))

