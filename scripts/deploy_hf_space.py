#!/usr/bin/env python3
"""Deploy the online judge to a Hugging Face Docker Space.

    pip install huggingface_hub
    HF_TOKEN=hf_... python scripts/deploy_hf_space.py --space <user>/distributed-oj

Creates the Space if needed, uploads every git-tracked file plus the
all-in-one Dockerfile (deploy/huggingface/Dockerfile) at the Space root, and
optionally stores ADMIN_PASSWORD / SECRET_KEY from the environment as Space
secrets. Hugging Face then builds and starts the container.
"""

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent.parent

SPACE_CARD = """---
title: Distributed Online Judge
emoji: ⚖️
colorFrom: green
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
short_description: Online judge for Python, C++ and Java with live verdicts
---

"""


def stage(target: Path) -> None:
    files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True).stdout.decode().split("\0")
    for name in filter(None, files):
        source = ROOT / name
        if not source.is_file():  # deleted in the working tree
            continue
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    shutil.copy2(ROOT / "deploy" / "huggingface" / "Dockerfile", target / "Dockerfile")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    (target / "README.md").write_text(SPACE_CARD + readme, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--space", required=True, help="owner/name of the Space")
    parser.add_argument("--private", action="store_true")
    args = parser.parse_args()

    api = HfApi(token=os.environ.get("HF_TOKEN"))
    api.create_repo(args.space, repo_type="space", space_sdk="docker", private=args.private, exist_ok=True)
    for key in ("ADMIN_PASSWORD", "SECRET_KEY", "DATABASE_URL"):
        if os.environ.get(key):
            api.add_space_secret(args.space, key, os.environ[key])
            print(f"set Space secret {key}")

    with tempfile.TemporaryDirectory() as tmp:
        stage(Path(tmp))
        commit = api.upload_folder(
            repo_id=args.space,
            repo_type="space",
            folder_path=tmp,
            delete_patterns=["*"],  # mirror: remove files deleted from the repo
            commit_message="Deploy from distributed-oj",
        )
    owner, name = args.space.split("/")
    print(f"uploaded: {commit.commit_url}")
    print(f"app URL:  https://{owner.lower()}-{name.lower().replace('_', '-').replace('.', '-')}.hf.space")


if __name__ == "__main__":
    main()
