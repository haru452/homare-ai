"""pip で入れた CUDA の DLL（cuBLAS・cuDNN）を Windows が見つけられるようにする。"""

import importlib
import os


def add_nvidia_dll_dirs() -> list[str]:
    added: list[str] = []
    for name in ("nvidia.cublas", "nvidia.cudnn"):
        try:
            pkg = importlib.import_module(name)
        except ImportError:
            continue
        for base in pkg.__path__:
            bin_dir = os.path.join(base, "bin")
            if os.path.isdir(bin_dir):
                os.add_dll_directory(bin_dir)
                os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")
                added.append(bin_dir)
    return added
