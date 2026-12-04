from __future__ import annotations

import os

# Qt must select its platform before the first QApplication is created.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
