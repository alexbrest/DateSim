"""deploy.py: put the gate (gate.py) on Cloud Run as datingsim-gate (project footbots-a3069, europe-west1). Safe to run again.

  python director\\gate\\deploy.py           everything below
  python director\\gate\\deploy.py --users   only push users.local.json (add / remove a user), then a new revision
  python director\\gate\\deploy.py --code    only build and deploy the code
What it does:
  1. secret ds-runpod-key from the line RUNPOD_GRAPH_API= of game\\.env
  2. secret ds-gate-users from director\\gate\\users.local.json (made with "alex" and "friend" and fresh tokens if missing)
  3. the service account ds-guest-relay may read ds-runpod-key, ds-gate-users and ds-ssh-key
  4. `gcloud beta run deploy datingsim-gate --source director\\gate` (built by Cloud Build), the secrets as env
     (this PC's gcloud 354 has --set-secrets only in beta)
No secret value is printed. Prints the service's address at the end and writes it to director\\gate\\url.txt.
"""
import json, secrets, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
GCLOUD = r"C:\Program Files (x86)\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd"
PROJECT, REGION, SERVICE = "footbots-a3069", "europe-west1", "datingsim-gate"
SA = f"ds-guest-relay@{PROJECT}.iam.gserviceaccount.com"
USERS = HERE / "users.local.json"
A = sys.argv[1:]


def g(*a, data=None, check=True):
    """gcloud a... --project P -> (returncode, stdout); data: bytes for stdin. gcloud's output is shown only on an error."""
    r = subprocess.run([GCLOUD, *a, "--project", PROJECT, "--quiet"], input=data, capture_output=True)
    if check and r.returncode:
        raise SystemExit(f"gcloud {' '.join(a[:4])} failed:\n{r.stderr.decode('utf-8', 'replace')[-1500:]}")
    return r.returncode, r.stdout.decode("utf-8", "replace")


def put_secret(name, data):
    """a new latest version of secret name (made if missing); the versions before it are destroyed"""
    if g("secrets", "describe", name, check=False)[0]:
        g("secrets", "create", name, "--replication-policy", "automatic")
    _, out = g("secrets", "versions", "add", name, "--data-file=-", "--format", "value(name)", data=data.encode("utf-8"))
    new = out.strip().rsplit("/", 1)[-1]
    _, old = g("secrets", "versions", "list", name, "--filter", "state=ENABLED", "--format", "value(name)")
    for v in old.split():
        if v != new: g("secrets", "versions", "destroy", v, "--secret", name, check=False)


def runpod_key():
    for l in (ROOT / "game" / ".env").read_text(encoding="utf-8").splitlines():
        if l.startswith("RUNPOD_GRAPH_API="): return l.split("=", 1)[1].strip().strip('"')
    raise SystemExit("RUNPOD_GRAPH_API not in game\\.env")


def users():
    if not USERS.is_file():
        USERS.write_text(json.dumps({secrets.token_hex(16): {"name": "alex", "pod": "ds-dir-alex"},
                                     secrets.token_hex(16): {"name": "friend", "pod": "ds-dir-friend"}}, indent=1) + "\n", encoding="utf-8")
        print("made users.local.json with alex and friend")
    u = json.loads(USERS.read_text(encoding="utf-8"))            # (a broken file must not go up)
    assert all({"name", "pod"} <= set(v) for v in u.values()), "each user needs name and pod"
    put_secret("ds-gate-users", json.dumps(u))
    print("users pushed:", ", ".join(v["name"] for v in u.values()))


def setup():
    put_secret("ds-runpod-key", runpod_key())
    users()
    for s in ("ds-runpod-key", "ds-gate-users", "ds-ssh-key"):
        g("secrets", "add-iam-policy-binding", s, "--member", f"serviceAccount:{SA}", "--role", "roles/secretmanager.secretAccessor")
    print("secrets ready")


def code():
    r = subprocess.run([GCLOUD, "beta", "run", "deploy", SERVICE, "--source", str(HERE), "--project", PROJECT, "--region", REGION, "--quiet",
                        "--service-account", SA, "--allow-unauthenticated", "--min-instances", "0", "--max-instances", "1",
                        "--cpu", "1", "--memory", "512Mi", "--timeout", "300",
                        "--set-secrets", "RUNPOD_GRAPH_API=ds-runpod-key:latest,RUNPOD_SSH_KEY=ds-ssh-key:latest,GATE_USERS=ds-gate-users:latest"])
    if r.returncode: raise SystemExit("deploy failed (see gcloud's output above)")
    url = g("run", "services", "describe", SERVICE, "--region", REGION, "--format", "value(status.url)")[1].strip()
    (HERE / "url.txt").write_text(url + "\n")
    print("address:", url)


if __name__ == "__main__":
    if "--users" in A: users(); code()
    else:
        if "--code" not in A: setup()
        code()
