import sys

from resizephotos.cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["ui"]))
