"""Log command results and report deterministic checks."""

from hashlib import sha256
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

from common import llm


def record_artifact(runner, path, data):
    runner.artefacts.append({"chemin": str(path), "sha256": sha256(data).hexdigest(), "octets": len(data)})


def write_artifact(runner, path, data, *, mode=0o600):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(data)
            handle.close()
            temporary.chmod(mode)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    record_artifact(runner, path, data)


class Runner:
    def __init__(self, journal, out, agent):
        self.journal = journal
        self.out = out
        self.agent = agent
        self.password = os.environ.get("LAB_ADMIN_PASSWORD")
        self.user_password = os.environ.get("LAB_USER_PASSWORD")
        self.secrets = set()
        self.secret_pattern = None
        self.add_secret(self.password)
        self.add_secret(self.user_password)
        self.checks = []
        self.artefacts = []
        self.container_locale = None

    def add_secret(self, secret):
        if secret and secret not in self.secrets:
            self.secrets.add(secret)
            secrets = sorted(self.secrets, key=len, reverse=True)
            self.secret_pattern = re.compile("|".join(map(re.escape, secrets)))

    def redact(self, text):
        if self.secret_pattern:
            return self.secret_pattern.sub("[MASQUÉ]", text)
        return text

    def log(self, text):
        self.journal.write(self.redact(text) + "\n")
        self.journal.flush()

    def output(self, status, stdout, stderr):
        self.log(f"Exit: {status}")
        for label, value in (("stdout", stdout), ("stderr", stderr)):
            if isinstance(value, bytes):
                value = value.decode("utf-8-sig", errors="replace")
            sanitized = self.redact((value or "")).strip()
            if len(sanitized) > 4000:
                sanitized = sanitized[:2000] + "\n[… sortie tronquée …]\n" + sanitized[-2000:]
            self.log(f"{label}:\n{sanitized}")

    def run(self, cmd, *, env_secret=False, user_secret=False, password=None, check=False, timeout, quiet=False):
        env = os.environ.copy()
        env.pop("LAB_ADMIN_PASSWORD", None)
        env.pop("LAB_USER_PASSWORD", None)
        env.pop("PASSWD", None)
        env["LC_ALL"] = "C"
        if self.container_locale:
            for prefix in (["sudo", "-n", "podman", "exec"],
                           ["sudo", "-n", "--preserve-env=PASSWD", "podman", "exec"]):
                if cmd[:len(prefix)] == prefix:
                    cmd = [*prefix, "-e", f"LC_ALL={self.container_locale}", *cmd[len(prefix):]]
                    break
        if password is not None:
            self.add_secret(password)
            env_secret = True
        if self.secret_pattern and any(self.secret_pattern.search(arg) for arg in cmd):
            raise ValueError("Le mot de passe doit être transmis par l’environnement.")
        label = shlex.join(cmd)
        self.log(f"$ {label}")
        try:
            if env_secret:
                if password is None:
                    password = self.user_password if user_secret else self.password
                if not password:
                    variable = "LAB_USER_PASSWORD" if user_secret else "LAB_ADMIN_PASSWORD"
                    raise ValueError(f"{variable} doit être défini.")
                env["PASSWD"] = password
            result = subprocess.run(
                cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                encoding="utf-8", errors="replace", check=False, timeout=timeout,
            )
        except subprocess.TimeoutExpired as error:
            self.output("délai dépassé", None if quiet else error.stdout, None if quiet else error.stderr)
            raise RuntimeError(f"Délai dépassé ({timeout:g} s) pour {label}.") from None
        except (OSError, ValueError, KeyboardInterrupt) as error:
            self.output("indisponible", "", str(error))
            raise
        self.output(result.returncode, None if quiet else result.stdout, None if quiet else result.stderr)
        if check and result.returncode:
            raise RuntimeError(f"Code {result.returncode} pour {label}. Voir journal.txt.")
        return result

    def event(self, state, message):
        llm.event(self.out, self.agent, state, self.redact(message))

    def record(self, name, ok, detail):
        name, detail = self.redact(name), self.redact(detail)
        self.checks.append({"nom": name, "ok": bool(ok), "detail": detail})
        self.event("check", f"{'OK' if ok else 'ÉCHEC'} {name} — {detail}")

    def inspect(self, name, probe):
        try:
            ok, detail = probe()
        except (OSError, RuntimeError, ValueError) as error:
            ok, detail = False, str(error)
        self.record(name, ok, detail)
        return ok
