"""Static checks that keep the Dockerfile reproducible (the image itself is built and run by
scripts/check_image.sh, which needs Docker)."""

import re
from pathlib import Path

DOCKERFILE = (Path(__file__).parent.parent / "Dockerfile").read_text()


def test_every_image_is_pinned_by_digest() -> None:
    refs = re.findall(r"(?:FROM|--from=|PYTHON_IMAGE=)\s*([^\s]+)", DOCKERFILE)
    images = [r for r in refs if ":" in r and not r.startswith("${")]
    assert images and all("@sha256:" in r for r in images), images


def test_dependencies_install_from_the_lock_only() -> None:
    assert "uv sync --locked --no-install-project --no-dev" in DOCKERFILE
    assert "pip install" not in DOCKERFILE


def test_the_runtime_runs_as_a_non_root_user() -> None:
    runtime = DOCKERFILE.split("# ---- runtime")[1]
    assert "USER app" in runtime and "/bin/uv" not in runtime
