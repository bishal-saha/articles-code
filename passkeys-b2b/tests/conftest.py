import sys
from pathlib import Path

# Let tests import the folder's package directly.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # soft_authenticator
