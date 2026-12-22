#!/usr/bin/env python3
"""Manage simulation campaign lifecycle: init, status, list jobs.

This script initializes campaign tracking structures and provides
status summaries for multi-simulation campaigns.

Usage:
    python campaign_manager.py --action init --config-dir ./sweep --command "python sim.py --config {config}"
    python campaign_manager.py --action status --config-dir ./sweep

Output (JSON):
    {
        "campaign_id": "sweep_001",
        "status": "in_progress",
        "jobs": {"pending": 10, "running": 2, "completed": 5, "failed": 1},
        "progress": 0.33
    }
"""

import argparse
import json
import os
import re
import shlex
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

# Characters allowed in file paths used in command interpolation
_SAFE_PATH_PATTERN = re.compile(r"^[a-zA-Z0-9_./ \\:~-]+$")


def generate_campaign_id() -> str:
    """Generate a unique campaign identifier."""
    return f"campaign_{uuid.uuid4().hex[:8]}"


def load_manifest(config_dir: str) -> Dict[str, Any]:
    """Load campaign manifest from config directory."""
    manifest_path = os.path.join(config_dir, "manifest.json")
    if not os.path.exists(manifest_path):
        raise ValueError(f"Manifest not found: {manifest_path}")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("configs"), list):
        raise ValueError(f"Manifest must be an object with a 'configs' list: {manifest_path}")
    return manifest


def load_campaign(config_dir: str) -> Dict[str, Any]:
    """Load campaign state from config directory."""
    campaign_path = os.path.join(config_dir, "campaign.json")
    if not os.path.exists(campaign_path):
        raise ValueError("Campaign not initialized. Run with --action init first.")
    with open(campaign_path, "r", encoding="utf-8") as f:
        campaign = json.load(f)
    if not isinstance(campaign, dict) or not isinstance(campaign.get("jobs"), list):
        raise ValueError(f"Campaign file must be an object with a 'jobs' list: {campaign_path}")
    return campaign


def save_campaign(config_dir: str, campaign: Dict[str, Any]) -> None:
    """Save campaign state to config directory."""
    campaign_path = os.path.join(config_dir, "campaign.json")
    with open(campaign_path, "w", encoding="utf-8") as f:
        json.dump(campaign, f, indent=2)


def _validate_command_template(template: str) -> None:
    """Validate that a command template is safe for shell interpolation.

    Rejects empty templates, control characters (including newlines), and
    dangerous shell chaining/redirection operators outside the {config}
    placeholder.

    Raises:
        ValueError: If the template contains suspicious patterns
    """
    if not template or not template.strip():
        raise ValueError("Command template must be non-empty")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in template):
        raise ValueError(
            f"Command template contains control characters or newlines: {template!r}. "
            "Use a single-line command or wrapper script."
        )
    # Remove the {config} placeholder for analysis
    remainder = template.replace("{config}", "PLACEHOLDER")
    # Reject shell chaining, substitution, and redirection operators
    dangerous = re.compile(r"[;|&`$<>]")
    if dangerous.search(remainder):
        raise ValueError(
            f"Command template contains potentially dangerous shell operators: {template!r}. "
            "Use a wrapper script if complex shell logic is needed."
        )


def init_campaign(
    config_dir: str,
    command_template: str,
    output_pattern: Optional[str] = None,
    force: bool = False,
) -> Dict[str, Any]:
    """Initialize a new campaign from sweep configurations.

    Args:
        config_dir: Directory containing sweep configs and manifest
        command_template: Command to run, with {config} placeholder
        output_pattern: Pattern for output files (optional)
        force: Replace an existing campaign that already has recorded progress

    Returns:
        Campaign state dictionary

    Raises:
        ValueError: If command template contains dangerous shell operators
    """
    _validate_command_template(command_template)
    manifest = load_manifest(config_dir)

    # Initializing again resets every job to pending. That is harmless for a
    # campaign that has not started, but would erase recorded progress.
    if not force and os.path.exists(os.path.join(config_dir, "campaign.json")):
        started = [j for j in load_campaign(config_dir)["jobs"] if j.get("status") != "pending"]
        if started:
            raise ValueError(
                f"Campaign already has {len(started)} job(s) with recorded progress in "
                f"{config_dir}. Use --force to discard it and start over."
            )

    campaign_id = generate_campaign_id()

    base_dir = Path(config_dir).resolve()
    jobs = []
    for i, config_file in enumerate(manifest["configs"]):
        if not isinstance(config_file, str) or not config_file.strip():
            raise ValueError(f"Invalid config file entry in manifest: {config_file!r}")
        normalized_rel = config_file.replace("\\", "/")
        if normalized_rel.startswith("/") or ".." in Path(normalized_rel).parts:
            raise ValueError(
                f"Config path escapes campaign directory: {config_file!r}"
            )
        resolved_cfg = (base_dir / config_file).resolve()
        if not resolved_cfg.is_relative_to(base_dir):
            raise ValueError(
                f"Config path escapes campaign directory: {config_file!r}"
            )
        config_path = os.path.join(config_dir, config_file)

        # Validate config path before interpolating into shell command
        if not _SAFE_PATH_PATTERN.match(config_path):
            raise ValueError(
                f"Config path contains unsafe characters: {config_path!r}. "
                "Paths must only contain alphanumerics, '.', '_', '/', '\\', ':', '~', '-', and spaces."
            )

        # Use shlex.quote to prevent shell metacharacter injection
        safe_path = shlex.quote(config_path)
        job = {
            "job_id": f"job_{i:04d}",
            "config_file": config_file,
            "config_path": config_path,
            "command": command_template.replace("{config}", safe_path),
            "status": "pending",
            "start_time": None,
            "end_time": None,
            "exit_code": None,
            "output_file": None,
        }
        jobs.append(job)

    campaign = {
        "campaign_id": campaign_id,
        "config_dir": os.path.abspath(config_dir),
        "command_template": command_template,
        "output_pattern": output_pattern,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "jobs": jobs,
        "manifest": manifest,
    }

    save_campaign(config_dir, campaign)
    return campaign


def get_campaign_status(config_dir: str) -> Dict[str, Any]:
    """Get current campaign status summary.

    Returns:
        Dictionary with campaign_id, status, jobs counts, progress
    """
    campaign = load_campaign(config_dir)

    # Count job statuses
    status_counts = {"pending": 0, "running": 0, "completed": 0, "failed": 0}
    for job in campaign["jobs"]:
        status = job["status"]
        if status in status_counts:
            status_counts[status] += 1
        else:
            status_counts[status] = 1

    total = len(campaign["jobs"])
    completed = status_counts.get("completed", 0)
    failed = status_counts.get("failed", 0)
    progress = (completed + failed) / total if total > 0 else 0.0

    # Determine overall status
    if status_counts["pending"] == total:
        overall_status = "not_started"
    elif completed + failed == total:
        overall_status = "completed" if failed == 0 else "completed_with_failures"
    elif status_counts["running"] > 0:
        overall_status = "in_progress"
    else:
        overall_status = "in_progress"

    return {
        "campaign_id": campaign["campaign_id"],
        "status": overall_status,
        "jobs": status_counts,
        "progress": round(progress, 4),
        "total_jobs": total,
        "created_at": campaign.get("created_at", "unknown"),
    }


def list_jobs(config_dir: str, status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    """List jobs in campaign, optionally filtered by status.

    Args:
        config_dir: Campaign directory
        status_filter: Filter by status (pending, running, completed, failed)

    Returns:
        List of job dictionaries
    """
    campaign = load_campaign(config_dir)

    jobs = campaign["jobs"]
    if status_filter:
        jobs = [j for j in jobs if j["status"] == status_filter]

    return jobs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Manage simulation campaign lifecycle.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--action",
        required=True,
        choices=["init", "status", "list"],
        help="Action to perform",
    )
    parser.add_argument(
        "--config-dir",
        required=True,
        help="Directory containing sweep configurations",
    )
    parser.add_argument(
        "--command",
        default="python sim.py --config {config}",
        help="Command template with {config} placeholder (for init)",
    )
    parser.add_argument(
        "--output-pattern",
        default=None,
        help="Pattern for output files, e.g., 'result_{job_id}.json'",
    )
    parser.add_argument(
        "--status-filter",
        choices=["pending", "running", "completed", "failed"],
        default=None,
        help="Filter jobs by status (for list action)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="For init: replace a campaign that already has recorded progress",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output in JSON format",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    try:
        if args.action == "init":
            result = init_campaign(
                config_dir=args.config_dir,
                command_template=args.command,
                output_pattern=args.output_pattern,
                force=args.force,
            )
            if args.json:
                output = {
                    "campaign_id": result["campaign_id"],
                    "total_jobs": len(result["jobs"]),
                    "config_dir": result["config_dir"],
                    "command_template": result["command_template"],
                }
                print(json.dumps(output, indent=2))
            else:
                print(f"Campaign initialized: {result['campaign_id']}")
                print(f"Total jobs: {len(result['jobs'])}")
                print(f"Config dir: {result['config_dir']}")

        elif args.action == "status":
            result = get_campaign_status(args.config_dir)
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                print(f"Campaign: {result['campaign_id']}")
                print(f"Status: {result['status']}")
                print(f"Progress: {result['progress']*100:.1f}%")
                print(f"Jobs: pending={result['jobs']['pending']}, "
                      f"running={result['jobs']['running']}, "
                      f"completed={result['jobs']['completed']}, "
                      f"failed={result['jobs']['failed']}")

        elif args.action == "list":
            jobs = list_jobs(args.config_dir, args.status_filter)
            if args.json:
                print(json.dumps({"jobs": jobs}, indent=2))
            else:
                for job in jobs:
                    print(f"{job['job_id']}: {job['status']} - {job['config_file']}")

    except (OSError, ValueError) as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
