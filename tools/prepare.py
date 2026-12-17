"""Build the runtime config in Docker volumes; never write secrets to the checkout."""
import os
import re
import secrets
from pathlib import Path


def prepare(src, dest, auth):
    auth.mkdir(parents=True, exist_ok=True)
    pwfile = auth / "password"
    if not pwfile.exists():
        temp = auth / ".new"
        temp.write_text(secrets.token_hex(24) + "\n", encoding="ascii")
        temp.chmod(0o600)
        temp.replace(pwfile)
    password = pwfile.read_text().strip()
    if not re.fullmatch("[0-9a-f]{48}", password):
        raise ValueError("Invalid generated MQTT password file")
    for sub in ("automation", "icons", "scripts", "sounds", "tags", "yaml"):
        (dest / sub).mkdir(parents=True, exist_ok=True)
    for f in src.rglob("*"):
        if not f.is_file() or f.name.startswith("."):
            continue
        target = dest / f.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        if f.name.endswith(".things.in"):
            target = target.with_suffix("")
            data = f.read_text(encoding="utf-8").replace("__HOST__", "mosquitto")
            data = data.replace("__PASSWORD__", password).encode()
        else:
            data = f.read_bytes()
        if target.exists() and target.read_bytes() == data:
            continue
        tmp = target.with_name("." + target.name + ".tmp")
        tmp.write_bytes(data)
        tmp.chmod(0o600 if target.suffix == ".things" else 0o644)
        if os.geteuid() == 0:
            os.chown(tmp, 9001, 9001)
        tmp.replace(target)
    print("openHAB configuration prepared.")


if __name__ == "__main__":
    prepare(Path("/source"), Path("/conf"), Path("/auth"))
