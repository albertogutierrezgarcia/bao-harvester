# Setup notes

Personal reference for running this on different machines and managing the
two-GitHub-account setup on a single Mac.

## Cloning and running on a new machine

The harvest is designed to run on a different machine than the one used for
development (it's long-running and produces ~80-200 GB of data).

```bash
# 1. Clone
git clone git@github.com-personal:albertogutierrezgarcia/bao-harvester.git
# Or via HTTPS if you don't have SSH set up on the new machine:
# git clone https://github.com/albertogutierrezgarcia/bao-harvester.git
cd bao-harvester

# 2. Set up Python environment
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3. (Optional) Point data dirs at an external disk before running
export BAO_PDF_DIR=/mnt/storage/bao_pdfs
export BAO_META_DIR=/mnt/storage/bao_metadata
export BAO_MANIFEST=/mnt/storage/manifest.jsonl
export BAO_FAILED_LOG=/mnt/storage/failed.log

# 4. Smoke test on the smallest periodical (~30-60 min, 802 files)
./run.sh 1985-1987
tail -f download.log
# Ctrl+C to stop tailing — download keeps running in background

# 5. When smoke test is clean, kick off the full harvest
./run.sh
tail -f download.log
```

Check progress from any terminal:

```bash
python harvest_bao.py status
```

Stop cleanly (safe — resumable):

```bash
./stop.sh
```

Resume — same `./run.sh` command. The manifest + on-disk scan handle dedup.

### Carrying metadata across machines (optional)

The `list` and `index` stages produce ~500 KB of small JSON files in
`metadata/`. If you've already run them on one machine, copy that directory
to the new machine before `./run.sh` to skip ~3 minutes of re-fetching:

```bash
# On old machine
tar czf bao_metadata.tar.gz metadata/

# Copy via scp / cloud drive / USB stick, then on new machine:
tar xzf bao_metadata.tar.gz
```

`./run.sh` will see the cached files and short-circuit the index stage.

## Multi-account GitHub on macOS

This Mac has two GitHub accounts:
- **Work**: `agutierrezamperon` (default SSH key `~/.ssh/id_ed25519`)
- **Personal**: `albertogutierrezgarcia` (key `~/.ssh/id_ed25519_personal`)

### One-time setup

Generate a second SSH key for the personal account:

```bash
ssh-keygen -t ed25519 -C "a.gutierrezgarcia@gmail.com" -f ~/.ssh/id_ed25519_personal
```

Add the **public** key (`~/.ssh/id_ed25519_personal.pub`) to the personal
GitHub account at https://github.com/settings/keys.

Create `~/.ssh/config`:

```
Host github.com-work
  HostName github.com
  User git
  IdentityFile ~/.ssh/id_ed25519
  IdentitiesOnly yes

Host github.com-personal
  HostName github.com
  User git
  IdentityFile ~/.ssh/id_ed25519_personal
  IdentitiesOnly yes

Host github.com
  HostName github.com
  User git
  IdentityFile ~/.ssh/id_ed25519
  IdentitiesOnly yes
```

`chmod 600 ~/.ssh/config`.

Verify both aliases auth as the right account:

```bash
ssh -T git@github.com-work       # → "Hi agutierrezamperon!"
ssh -T git@github.com-personal   # → "Hi albertogutierrezgarcia!"
```

### Per-repo identity (critical)

`git config --global user.email` is the **work** address on this Mac. Don't
change that — it would stamp work commits with the personal address. Instead,
set the identity **per-repo** for personal projects:

```bash
cd ~/code/personal-project
git config user.name "Alberto Gutiérrez"
git config user.email "a.gutierrezgarcia@gmail.com"
git remote set-url origin git@github.com-personal:albertogutierrezgarcia/REPO.git

# Sanity-check before pushing
git config user.email   # MUST be personal
git remote -v           # MUST contain github.com-personal
```

### Creating a new personal repo from scratch

```bash
# 1. Create the empty repo on github.com while logged into PERSONAL account.
#    Repository name = whatever. NO README/.gitignore/license — repo must be empty.
#    Make sure the avatar top-right is `albertogutierrezgarcia` before clicking Create.

# 2. Local init
mkdir -p ~/code/REPO && cd ~/code/REPO
# (... add files ...)
git init -b main
git config user.name "Alberto Gutiérrez"
git config user.email "a.gutierrezgarcia@gmail.com"
git remote add origin git@github.com-personal:albertogutierrezgarcia/REPO.git

# 3. Verify and push
git config user.email           # personal email
git remote -v                   # github.com-personal
git add .
git status                      # eyeball what's about to be committed
git commit -m "Initial commit"
git push -u origin main
```

Common failure modes:

- **"Repository not found"** — the GitHub repo doesn't exist yet, or has a typo
  in its name (leading hyphen, capital letters, etc). Open the repo URL in a
  browser to confirm.
- **Push lands on wrong account** — `git remote -v` shows `github.com` instead
  of `github.com-personal`. Fix with `git remote set-url`.
- **Commits stamped with wrong email** — forgot to run `git config user.email`
  per-repo. Fix retroactively: `git commit --amend --reset-author --no-edit`,
  then `git push --force-with-lease`. (Only safe before others have pulled.)

## Provenance for this repo

Reverse-engineering process and endpoint discovery are in `NOTES.md`.
The reverse-engineering was done in May 2026 against DSpace 5.11 running at
`liburutegibiltegi.bizkaia.eus`. If the library upgrades to DSpace 7+,
endpoints will likely change and the script will need updating.
