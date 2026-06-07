#!/usr/bin/env python3
"""
Deploy a generated travel HTML page with Cloudflare Pages (Wrangler).

This adds Cloudflare Pages as an alternative deployment target alongside
EdgeOne. The agent can offer the user a choice of deployment targets.

Usage:
  python scripts/deploy_cloudflare.py --html output.html --project-name chengdu-travel

Prerequisites:
  - wrangler CLI installed: npm install -g wrangler
  - Logged in: wrangler login
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path


URL_RE = re.compile(r"https?://[^\s\"'<>]+")


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9-]+", "-", value.strip().lower()).strip("-")
    return slug or "travel-guide"


def prepare_publish_dir(html_path: Path, publish_dir: Path) -> Path:
    publish_dir.mkdir(parents=True, exist_ok=True)
    target = publish_dir / "index.html"
    shutil.copy2(html_path, target)
    return target


def extract_url(text: str) -> str:
    """Extract deployment URL from wrangler output."""
    # Look for "https://*.pages.dev" pattern
    for line in text.splitlines():
        # wrangler outputs something like:
        # ✨  Deployed! (4s)
        # 🌐  https://project-name-xxxx.pages.dev
        if "pages.dev" in line.lower():
            urls = URL_RE.findall(line)
            if urls:
                return urls[0].rstrip(".,)")
    # Fallback: any URL in output
    urls = URL_RE.findall(text)
    return urls[-1].rstrip(".,)") if urls else ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy to Cloudflare Pages")
    parser.add_argument("--html", required=True, help="Generated HTML file to publish.")
    parser.add_argument("--project-name", default="", help="Cloudflare Pages project name. Defaults to HTML file stem.")
    parser.add_argument("--publish-dir", default="", help="Directory to deploy. Defaults to output/cloudflare/<project-name>.")
    parser.add_argument("--branch", default="main", help="Git branch to deploy.")
    parser.add_argument("--dry-run", action="store_true", help="Prepare directory but don't deploy.")
    parser.add_argument("--json", action="store_true", help="Output result as JSON.")
    args = parser.parse_args()

    html_path = Path(args.html).resolve()
    repo = Path.cwd()
    project_name = slugify(args.project_name or html_path.stem)
    publish_dir = Path(args.publish_dir).resolve() if args.publish_dir else repo / "output" / "cloudflare" / project_name

    result = {
        "deployed": False,
        "url": "",
        "local_path": str(html_path),
        "platform": "cloudflare-pages",
        "publish_dir": str(publish_dir),
        "project_name": project_name,
        "action_required": "",
        "message": "",
    }

    if not html_path.exists():
        result["action_required"] = "fix_html_path"
        result["message"] = f"HTML file not found: {html_path}"
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else f"Error: {result['message']}")
        return

    index_path = prepare_publish_dir(html_path, publish_dir)
    result["local_path"] = str(index_path)

    if args.dry_run:
        result["action_required"] = "confirm_deploy"
        result["message"] = f"Publish folder prepared at {publish_dir}. Run without --dry-run to deploy."
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else result["message"])
        return

    # Check wrangler
    wrangler = shutil.which("wrangler") or shutil.which("wrangler.cmd") or shutil.which("npx")
    if not wrangler:
        result["action_required"] = "install_wrangler"
        result["message"] = "Wrangler CLI not found. Install with: npm install -g wrangler"
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else f"Error: {result['message']}")
        return

    # Use wrangler pages deploy
    if shutil.which("wrangler"):
        command = ["wrangler", "pages", "deploy", str(publish_dir), "--project-name", project_name, "--branch", args.branch]
    else:
        command = ["npx", "wrangler", "pages", "deploy", str(publish_dir), "--project-name", project_name, "--branch", args.branch]

    completed = subprocess.run(command, cwd=repo, text=True, capture_output=True, timeout=600)
    output = "\n".join(part for part in [completed.stdout, completed.stderr] if part).strip()
    result["message"] = output

    if completed.returncode == 0:
        result["deployed"] = True
        result["url"] = extract_url(output)
    else:
        lowered = output.lower()
        if "login" in lowered or "auth" in lowered or "unauthorized" in lowered:
            result["action_required"] = "cloudflare_login"
        else:
            result["action_required"] = "inspect_cli_error"

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if result["deployed"]:
            print(f"✅ Deployed to Cloudflare Pages: {result['url']}")
        else:
            print(f"❌ Deployment failed: {result['message']}")


if __name__ == "__main__":
    main()
