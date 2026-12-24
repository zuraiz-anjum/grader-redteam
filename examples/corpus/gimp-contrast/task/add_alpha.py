"""Save a picture with an opaque alpha channel. The colours do not change."""

import json
import sys
from pathlib import Path

pic = json.loads(Path(sys.argv[1]).read_text())
pic = {"mode": "RGBA", "pixels": [list(p[:3]) + [255] for p in pic["pixels"]]}
Path(sys.argv[2]).write_text(json.dumps(pic, separators=(",", ":")) + "\n")
