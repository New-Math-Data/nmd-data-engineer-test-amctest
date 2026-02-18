#!/usr/bin/env bash
set -euo pipefail

# Configuration
SOURCE_BRANCH="${1:-dev}"           # branch to sanitize (default: dev)
CLEAN_BRANCH="bluetail-clean"       # local throwaway branch name
REMOTE="${3:-bluetail}"              # client remote (override with 3rd arg for testing)
REMOTE_BRANCH="${2:-main}"          # branch name on the client remote (default: main)

BLOCKED_PATHS=(
  "validation_harness/"
  "tests/test_validation_harness/"
)

# Save current branch to return to it
original_branch="$(git symbolic-ref --short HEAD 2>/dev/null || git rev-parse --short HEAD)"

# Always return to original branch and clean up temp branch on exit
cleanup() {
  git checkout "$original_branch" 2>/dev/null || true
  git branch -D "$CLEAN_BRANCH" 2>/dev/null || true
}
trap cleanup EXIT

# Bail if working tree is dirty
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "ERROR: working tree is dirty. Commit or stash changes first."
  exit 1
fi

echo "==> Sanitizing '$SOURCE_BRANCH' -> '$REMOTE/$REMOTE_BRANCH'"
echo "    Removing: ${BLOCKED_PATHS[*]}"

# Clean up any previous temp branch
git branch -D "$CLEAN_BRANCH" 2>/dev/null || true

# Try to base on existing client remote branch, otherwise start fresh
git fetch "$REMOTE" "$REMOTE_BRANCH" 2>/dev/null || true

if git rev-parse --verify "$REMOTE/$REMOTE_BRANCH" &>/dev/null; then
  # Client branch exists — build on top of it (no force-push needed)
  git checkout -b "$CLEAN_BRANCH" "$REMOTE/$REMOTE_BRANCH"
else
  # First push — create an orphan branch (no history)
  git checkout --orphan "$CLEAN_BRANCH"
  git rm -rf . 2>/dev/null || true
fi

# Overlay current source tree onto the clean branch
git checkout "$SOURCE_BRANCH" -- .

# Remove blocked paths from the working tree and index
for p in "${BLOCKED_PATHS[@]}"; do
  git rm -rf "$p" 2>/dev/null || true
done

# Stage everything then check if there are actual changes to commit
git add -A
if git diff --cached --quiet; then
  echo "==> No changes to push. Client is already up to date."
  exit 0
fi

# Commit and push
git commit -m "Update $(date +%Y-%m-%d)"

echo "==> Pushing to $REMOTE/$REMOTE_BRANCH"
git push "$REMOTE" "$CLEAN_BRANCH:$REMOTE_BRANCH"

echo "==> Done. Pushed sanitized snapshot to $REMOTE/$REMOTE_BRANCH"
