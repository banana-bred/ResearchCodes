#!/usr/bin/env python3
"""
sync-submodule-about.py

Reads .gitmodules, fetches each submodule's GitHub "About" via the GitHub API,
and writes them into README.md between two marker comment lines,  which are

    <!-- SUBMODULES:START -->
    <!-- SUBMODULES:END -->

The script replaces everything between them (and creates them if missing).

Usage:

    python3 sync-submodule-about.py

"""

import json
import os
import re
import subprocess
import sys
import urllib.request
import urllib.error

START = "<!-- SUBMODULES:START -->"
END = "<!-- SUBMODULES:END -->"
README = "README.md"

# README  DESCRIPTION OVERRIDE
OVERRIDES = {
  # "submod": "desc",
  "scripts": "Various scripts that I use daily. Not all are science-related, but several are.",
}


def git_config_regexp(pattern):
  """Return dict of submodule-name -> value for a .gitmodules key pattern."""
  try:
    out = subprocess.check_output(
      ["git", "config", "--file", ".gitmodules", "--get-regexp", pattern],
      text=True,
    )
  except subprocess.CalledProcessError:
    return {}
  result = {}
  for line in out.strip().splitlines():
    key, _, value = line.partition(" ")
    # -- keys: submodule.<name>.url
    name = key.split(".", 1)[1].rsplit(".", 1)[0]
    result[name] = value
  return result


def parse_owner_repo(url):
  """Extract (owner, repo) from an https or ssh GitHub URL, else None."""
  url = url.strip()
  if url.endswith(".git"): url = url[:-4]
  # -- git@github.com:owner/repo  or  ssh://git@github.com/owner/repo
  m = re.search(r"github\.com[:/]([^/]+)/([^/]+)$", url)
  if m: return m.group(1), m.group(2)
  return None


def fetch_about(owner, repo, token):
  api = f"https://api.github.com/repos/{owner}/{repo}"
  req = urllib.request.Request(api)
  req.add_header("Accept", "application/vnd.github+json")
  if token: req.add_header("Authorization", f"Bearer {token}")
  try:
    with urllib.request.urlopen(req) as resp:
      data = json.load(resp)
  except urllib.error.HTTPError as e:
    print(f"  ! {owner}/{repo}: HTTP {e.code}", file=sys.stderr)
    return None
  except urllib.error.URLError as e:
    print(f"  ! {owner}/{repo}: {e.reason}", file=sys.stderr)
    return None
  return {
    "description": (data.get("description") or "").strip(),
    "homepage": (data.get("homepage") or "").strip(),
    "topics": data.get("topics") or [],
    "html_url": data.get("html_url") or f"https://github.com/{owner}/{repo}",
  }


def build_sections(rows):
  blocks = []
  for name, url, about in rows:
    if about is None:
      body = "_(unavailable)_"
      link = url
    else:
      body = about["description"] or "_No description_"
      link = about["html_url"]
    blocks.append(f"### [{name}]({link})\n{body}")
  return "\n\n".join(blocks)


def write_readme(table):
  block = f"{START}\n{table}\n{END}"
  if os.path.exists(README):
    text = open(README, encoding="utf-8").read()
  else:
    text = "# Meta Repo\n\n## Submodules\n\n"
  if START in text and END in text:
    new = re.sub(
      re.escape(START) + r".*?" + re.escape(END),
      block,
      text,
      flags=re.DOTALL,
    )
  else:
    new = text.rstrip() + "\n\n## Submodules\n\n" + block + "\n"
  open(README, "w", encoding="utf-8").write(new)


def main():
  token = os.environ.get("GITHUB_TOKEN")
  urls = git_config_regexp(r"^submodule\..*\.url$")
  if not urls:
    print("No submodules found in .gitmodules.", file=sys.stderr)
    sys.exit(1)

  rows = []
  for name, url in sorted(urls.items(), key=lambda kv: kv[0].lower()):
    print(f"- {name} -> {url}")
    owner_repo = parse_owner_repo(url)
    if name in OVERRIDES:
      # -- manual override skips the API call, builds the link.
      link = (
        f"https://github.com/{owner_repo[0]}/{owner_repo[1]}"
        if owner_repo
        else url
      )
      about = {"description": OVERRIDES[name], "html_url": link}
    elif owner_repo:
      about = fetch_about(*owner_repo, token)
    else:
      about = None
    rows.append((name, url, about))

  write_readme(build_sections(rows))
  print(f"\nUpdated {README} with {len(rows)} submodule(s).")


if __name__ == "__main__": main()
