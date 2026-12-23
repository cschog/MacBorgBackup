"""Linux release paths, separate from the existing macOS version."""
from pathlib import Path

LINUX_VERSION = '0.8.0'
ROOT = Path(__file__).resolve().parents[3]
INSTALLED = (ROOT / 'linux-package.json').is_file()


def local_profile(home=None):
    return Path(home or Path.home()) / '.config/macborgbackup-linux/host.json'


def default_profile(root=ROOT, home=None):
    if (Path(root)/'linux-package.json').is_file():
        return local_profile(home)
    return Path(root)/'config/Frodo/host.json'


RELEASE_ID = LINUX_VERSION if INSTALLED else LINUX_VERSION + '-linux-dev'
