"""Run the checked-in CI Bash step against isolated, real Git objects."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from test_m05_gate import audit_repo, git, manifest


ROOT = Path(__file__).resolve().parents[1]
EVENT_REF = "refs/tags/v-release"
EVENT_REMOTE = "https://github.com/rtree-tests/candidate.git"
IDENTITY_ERROR = "Tag event after must match the fetched raw tag object"
AUDIT_TRACE = "+ python3 -I -X utf8 -c"
ZERO = "0" * 40


def audit_run_block() -> str:
    """Extract the actual named Bash block without a YAML dependency."""
    lines = (ROOT / "examples/ci/github-public-policy.yml").read_text(
        encoding="utf-8",
    ).splitlines()
    step = lines.index("      - name: Audit candidate Git objects")
    start = lines.index("        run: |", step) + 1
    block = []
    for line in lines[start:]:
        if line and not line.startswith("          "):
            break
        block.append(line[10:])
    assert block, "The real CI audit run block must exist"
    return "\n".join(block) + "\n"


@dataclass
class CiCase:
    """Keep only trusted harness paths and fixed local Git identities."""

    workspace: Path
    runner_temp: Path
    remote: Path
    commit: str
    auditor_commit: str
    bash: str

    def annotated_tag(self, message: str) -> str:
        """Replace the public tag with a distinct annotated object."""
        git(self.remote, "tag", "-f", "-am", message, "v-release", self.commit)
        return git(self.remote, "rev-parse", EVENT_REF)

    def run(self, event_after: str) -> subprocess.CompletedProcess[str]:
        """Execute the unmodified workflow block with file-only transport."""
        env = dict(os.environ)
        env.update(
            AUDITOR_COMMIT=self.auditor_commit,
            RTREE_PUBLISH_POLICY_JSON=manifest(),
            BEFORE=ZERO,
            AFTER=event_after,
            GITHUB_SERVER_URL="https://github.com",
            GITHUB_REPOSITORY="rtree-tests/candidate",
            GITHUB_WORKSPACE=self.workspace.as_posix(),
            GITHUB_EVENT_NAME="push",
            GITHUB_REF=EVENT_REF,
            RUNNER_TEMP=self.runner_temp.as_posix(),
            GIT_ALLOW_PROTOCOL="file",
            GIT_TERMINAL_PROMPT="0",
            GIT_CONFIG_COUNT="1",
            GIT_CONFIG_KEY_0=f"url.{self.remote.as_uri()}.insteadOf",
            GIT_CONFIG_VALUE_0=EVENT_REMOTE,
        )
        # Process-local config rewrites only this exact HTTPS fetch target.
        # Bash xtrace proves whether the real trusted auditor was invoked.
        return subprocess.run(
            [
                self.bash, "--noprofile", "--norc", "-e", "-o", "pipefail",
                "-x", "-c", audit_run_block(),
            ],
            cwd=self.workspace, env=env, check=False, capture_output=True,
            encoding="utf-8", errors="replace", timeout=30,
        )


@pytest.fixture
def ci_case(audit_repo: Path, tmp_path: Path) -> CiCase:
    """Create a bare candidate remote and checkout a pinned trusted auditor."""
    assert not tmp_path.resolve().is_relative_to(ROOT), (
        "Use a basetemp outside the repository for real CI script regression"
    )
    bash = shutil.which("bash")
    assert bash, "The actual CI script regression requires Bash"
    workspace = tmp_path / "trusted workspace"
    workspace.mkdir()
    trusted = workspace / "trusted-rtree"
    auditor_commit = git(ROOT, "rev-parse", "HEAD")
    git(tmp_path, "clone", "--no-checkout", "--template=", ROOT.as_uri(), str(trusted))
    git(trusted, "checkout", "--detach", auditor_commit)
    assert git(trusted, "rev-parse", "HEAD") == auditor_commit
    runner_temp = tmp_path / "runner temp"
    runner_temp.mkdir()
    remote = tmp_path / "candidate remote.git"
    git(tmp_path, "clone", "--bare", "--template=", str(audit_repo), str(remote))
    git(remote, "config", "user.name", "CI Tag Test")
    git(remote, "config", "user.email", "ci-tag@localhost")
    return CiCase(
        workspace, runner_temp, remote, git(audit_repo, "rev-parse", "HEAD"),
        auditor_commit, bash,
    )


def test_ci_script_accepts_matching_raw_annotated_tag(ci_case: CiCase) -> None:
    tag = ci_case.annotated_tag("Ordinary release")
    assert tag != ci_case.commit
    result = ci_case.run(tag)
    assert result.returncode == 0, result.stderr
    assert AUDIT_TRACE in result.stderr


def test_ci_script_accepts_matching_lightweight_tag(ci_case: CiCase) -> None:
    git(ci_case.remote, "tag", "v-release", ci_case.commit)
    assert git(ci_case.remote, "rev-parse", EVENT_REF) == ci_case.commit
    result = ci_case.run(ci_case.commit)
    assert result.returncode == 0, result.stderr
    assert AUDIT_TRACE in result.stderr


def test_ci_script_rejects_replaced_raw_tag_before_audit(ci_case: CiCase) -> None:
    first = ci_case.annotated_tag("First release object")
    second = ci_case.annotated_tag("Second release object")
    assert first != second
    for tag in (first, second):
        assert git(ci_case.remote, "rev-parse", f"{tag}^{{commit}}") == ci_case.commit
    result = ci_case.run(first)
    assert result.returncode == 1, result.stderr
    assert IDENTITY_ERROR in result.stderr, result.stderr
    assert AUDIT_TRACE not in result.stderr, result.stderr


def test_ci_script_rejects_peeled_event_before_audit(ci_case: CiCase) -> None:
    ci_case.annotated_tag("First release object")
    second = ci_case.annotated_tag("Second release object")
    assert git(ci_case.remote, "rev-parse", f"{second}^{{commit}}") == ci_case.commit
    result = ci_case.run(ci_case.commit)
    assert result.returncode == 1, result.stderr
    assert IDENTITY_ERROR in result.stderr, result.stderr
    assert AUDIT_TRACE not in result.stderr, result.stderr


def test_ci_script_auditor_rejects_matching_archive_object(ci_case: CiCase) -> None:
    tag = ci_case.annotated_tag(
        '{"kind":"rtree.branch-archive","schema_version":1,"status":"abandoned"}',
    )
    result = ci_case.run(tag)
    assert result.returncode == 1, result.stderr
    assert AUDIT_TRACE in result.stderr, result.stderr
    assert "废弃归档附注对象" in result.stderr
    assert IDENTITY_ERROR not in result.stderr
