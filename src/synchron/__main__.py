"""Allow `python -m synchron`."""
from synchron.app import main

if __name__ == "__main__":
    raise SystemExit(main())
