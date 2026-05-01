import sys

from .app import NaushApp


def main() -> int:
    try:
        NaushApp().run()
    except KeyboardInterrupt:
        return 130
    except EOFError:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
