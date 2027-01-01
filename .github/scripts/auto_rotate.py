#!/usr/bin/env python3
import base64
import os
import random
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

TOKEN = os.environ["AUTO_TOKEN"]
OWNER = "comradeonboard"
STATE_FILE = Path(".auto-loop-state")  # kept for compatibility, not used for order now

SNIPPETS = {
    "py": ("python", "def tick():\n    return 'ok'\n"),
    "js": ("javascript", "export const tick = () => 'ok';\n"),
    "ts": ("typescript", "export const tick = (): string => 'ok';\n"),
    "go": ("go", "package main\n\nfunc Tick() string { return \"ok\" }\n"),
    "rs": ("rust", "pub fn tick() -> &'static str { \"ok\" }\n"),
    "sh": ("bash", "tick() { echo ok; }\n"),
    "sql": ("sql", "SELECT 'ok' AS status;\n"),
    "html": ("html", "<span data-status=\"ok\">ok</span>\n"),
    "css": ("css", ".status { color: #2ea043; }\n"),
    "rb": ("ruby", "def tick\n  'ok'\nend\n"),
}

def run(cmd, cwd=None, check=True, capture=True, extra_env=None):
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    r = subprocess.run(cmd, cwd=cwd, check=check, text=True,
                       capture_output=capture, env=env)
    return r.stdout.strip() if capture else ""

def gh_json(args):
    out = run(["gh"] + args)
    return __import__("json").loads(out)

def pick_repo():
    repos = gh_json([
        "api", "--paginate", "user/repos?per_page=100&affiliation=owner",
        "--jq", '[.[] | select(.fork==false and .archived==false and (.default_branch!=null and .default_branch!="")) | {name:.name, branch:.default_branch, created:.created_at}]'
    ])
    if not repos:
        raise SystemExit("No repos found")
    # random pick (user asked for random across repos)
    return random.choice(repos)

def main():
    random.seed()
    # skip ~40% of runs for a lighter, more natural pattern
    if random.random() < 0.4:
        print("Skipping this run (keeping it light).")
        return
    repo = pick_repo()
    name = repo["name"]
    branch = repo["branch"]
    print(f"Selected repo: {name} ({branch})")

    ext = random.choice(list(SNIPPETS.keys()))
    lang, code = SNIPPETS[ext]
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")

    with tempfile.TemporaryDirectory() as tmp:
        clone_url = f"https://x-access-token:{TOKEN}@github.com/{OWNER}/{name}.git"
        r = subprocess.run(["git", "clone", "--quiet", "--depth", "1", "--branch", branch, clone_url, "repo"],
                           cwd=tmp, text=True, capture_output=True)
        if r.returncode != 0:
            print(f"Clone failed for {name}: {r.stderr.strip()}")
            return
        repo_dir = Path(tmp) / "repo"
        run(["git", "remote", "set-url", "origin", f"https://github.com/{OWNER}/{name}.git"], cwd=repo_dir)
        run(["git", "config", "user.name", "comradeonboard"], cwd=repo_dir)
        run(["git", "config", "user.email", "180728229+comradeonboard@users.noreply.github.com"], cwd=repo_dir)

        log_dir = repo_dir / "devlog"
        log_dir.mkdir(exist_ok=True)
        log_file = log_dir / "activity.md"
        entry = f"\n## {ts}\n\n```{lang}\n{code}```\n"
        with open(log_file, "a", encoding="utf-8") as f:
            if not log_file.exists() or log_file.stat().st_size == 0:
                f.write("# Dev activity log\n")
            f.write(entry)

        run(["git", "add", "devlog/activity.md"], cwd=repo_dir)
        diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=repo_dir)
        if diff.returncode == 0:
            print("No changes to commit.")
            return
        run(["git", "commit", "--quiet", "-m", f"chore: devlog update ({lang}) [skip ci]"], cwd=repo_dir)

        auth = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
        p = subprocess.run(
            ["git", "-c", f"http.extraheader=AUTHORIZATION: basic {auth}", "push", "--quiet", "origin", f"HEAD:{branch}"],
            cwd=repo_dir, text=True, capture_output=True)
        if p.returncode == 0:
            print(f"Committed to {name} ({lang})")
        else:
            print(f"Push failed for {name}: {p.stderr.strip()}")

if __name__ == "__main__":
    main()
