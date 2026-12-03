"""`python -m tfactory ...` is the same as the `tfactory` command."""

import sys

from .cli import main

sys.exit(main())
