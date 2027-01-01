"""Install the original verifier pins offline on a local Python 3.13 base."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import shutil

from raw_data import download_terminal, retrieve


def prepare(source,destination,wheels,extra):
    download_terminal(source)
    shutil.copytree(source,destination)
    for task in destination.iterdir():
        tests=task/"tests"
        script=tests/"test.sh"
        text=script.read_text()
        packages=re.findall(r"-w ([a-zA-Z0-9_-]+==[0-9.]+)",text)
        if "pytest==8.4.1" not in packages:
            raise ValueError("Missing upstream pins")
        shutil.copytree(wheels,tests/"wheels")
        if any(p.startswith("pandas==") for p in packages):
            shutil.copytree(extra,tests/"wheels",dirs_exist_ok=True)
        setup="python3 -m pip install --no-index --find-links=/tests/wheels "+" ".join(packages)+" || exit 2\n"
        text=text[:text.index("# Install curl")]+setup+text[text.index("# Check if"):]
        script.write_text(text[:text.index("uvx ")]+"python3 -m "+text[text.index("pytest --ctrf"):])
        env=task/"environment"
        original=(env/"Dockerfile").read_text().splitlines()
        lines=[s for s in original if s.startswith("#")]
        lines.extend(["FROM python:3.13-slim-bookworm","WORKDIR /app"])
        if "install -y curl git" in (source/task.name/"tests/test.sh").read_text():
            package=source.parent/"git.deb"
            retrieve("https://deb.debian.org/debian/pool/main/g/git/git_2.39.5-0+deb12u3_amd64.deb",package)
            if sha256(package.read_bytes()).hexdigest()!="637a85ddd6247fab13bdd0592f2f39aff04ce4dbf0655d3ab553ac359a38ce6f":
                raise ValueError("Unexpected Debian package.")
            shutil.copy2(package,env/"git.deb")
            lines+=["COPY git.deb /tmp/git.deb","RUN dpkg-deb -x /tmp/git.deb / && git --version"]
        lines.extend(s for s in original if s.startswith(("COPY ","RUN gzip ","ENV ")))
        (env/"Dockerfile").write_text("\n".join(lines)+"\n")
        assert (tests/"test_outputs.py").read_bytes()==(source/task.name/"tests/test_outputs.py").read_bytes()


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("source","destination","wheels","extra"):
        cli.add_argument(name,type=Path)
    args=cli.parse_args()
    prepare(**vars(args))
