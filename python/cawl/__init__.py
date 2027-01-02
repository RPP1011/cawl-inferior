"""Launch the existing Cawl interpreter without exposing its flat module names."""
from importlib.util import find_spec
import os
import sys


def main():
    script = find_spec("cawl._runtime.solve").origin
    os.execv(sys.executable, [sys.executable, "-EBS", script, *sys.argv[1:]])
