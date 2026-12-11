"""Offline tests for the HPC kit: ``hpc/sync`` and the ``hpc/batch_cpu/stage`` entry.

No cluster is contacted. ``ssh`` is a fake that runs the remote command locally in a
temporary "remote" directory, and ``scontrol``, ``scancel``, ``python`` and ``rsync``
are fakes that only record how they were called.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SYNC = ROOT / "hpc" / "sync"
STAGE = ROOT / "hpc" / "batch_cpu" / "stage"

CAMPAIGN_YAML = "campaign: demo\nproject_root: /unused\nmanifest: hpc/manifest.txt\n"


def _fake(path: Path, body: str):
    path.write_text("#!/usr/bin/env bash\n" + body)
    path.chmod(0o755)


@pytest.fixture
def cluster(tmp_path):
    """A project with hpc/sync, a fake cluster and the environment to drive it."""
    project = tmp_path / "proj"
    (project / "hpc").mkdir(parents=True)
    shutil.copy(SYNC, project / "hpc" / "sync")
    (project / "hpc" / "campaign.yaml").write_text(CAMPAIGN_YAML)
    remote = tmp_path / "remote"
    (remote / "proj").mkdir(parents=True)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "calls.log"
    cluster_log = tmp_path / "cluster.log"
    _fake(bin_dir / "ssh", f'echo "ssh $*" >> "{calls}"\nshift\nbash -c "$*"\n')
    _fake(bin_dir / "rsync", f'echo "rsync $*" >> "{calls}"\n')
    for name in ("scontrol", "scancel", "sbatch", "python"):
        _fake(bin_dir / name, f'echo "{name} $*" >> "{cluster_log}"\n')

    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "HPC_HOST": "fakehost",
        "HPC_BASE": str(remote),
        "PROJECT_NAME": "proj",
        "USER": "tester",
    }

    def run(*args, extra_env=None):
        return subprocess.run(
            ["bash", "hpc/sync", *args],
            cwd=project,
            env={**env, **(extra_env or {})},
            capture_output=True,
            text=True,
            timeout=60,
        )

    def lines(path):
        return path.read_text().splitlines() if path.exists() else []

    return {
        "run": run,
        "project": project,
        "remote": remote / "proj",
        "bin": bin_dir,
        "calls": lambda: lines(calls),
        "cluster": lambda: lines(cluster_log),
    }


def _actions(cluster, name="demo"):
    log = cluster["remote"] / "campaign" / name / "actions.log"
    return [json.loads(line) for line in log.read_text().splitlines()]


def test_help_works_before_any_configuration(tmp_path):
    shutil.copytree(ROOT / "hpc", tmp_path / "hpc", ignore=shutil.ignore_patterns("sync.conf"))
    env = {k: v for k, v in os.environ.items() if k not in ("HPC_HOST", "HPC_BASE")}
    process = subprocess.run(
        ["bash", "hpc/sync", "help"], cwd=tmp_path, env=env, capture_output=True, text=True
    )
    assert process.returncode == 0
    assert "act <action>" in process.stdout
    assert "status <campaign.yaml>" in process.stdout


def test_status_with_a_campaign_file_collects_and_pulls_the_digest(cluster):
    process = cluster["run"]("status", "hpc/campaign.yaml")

    assert process.returncode == 0, process.stderr
    assert cluster["cluster"]() == ["python -m autofit.campaign status hpc/campaign.yaml"]
    ssh_calls = [c for c in cluster["calls"]() if c.startswith("ssh")]
    assert len(ssh_calls) == 1
    (pull,) = [c for c in cluster["calls"]() if c.startswith("rsync")]
    assert "--include=*.md" in pull and "--exclude=*" in pull
    # cortex sync-runs reads the digest together with the tasks.jsonl beside it.
    assert "--include=tasks.jsonl" in pull
    assert pull.endswith(f"fakehost:{cluster['remote']}/campaign/demo/ {cluster['project']}/hpc/campaign/demo/")


def test_status_without_a_campaign_file_is_still_the_dry_run(cluster):
    process = cluster["run"]("status")

    assert process.returncode == 0, process.stderr
    assert "DRY RUN" in process.stdout
    assert cluster["cluster"]() == []


@pytest.mark.parametrize(
    "args, expected",
    [
        (["plan", "hpc/campaign.yaml", "--idle-cpus", "ral=100"],
         "python -m autofit.campaign plan hpc/campaign.yaml --idle-cpus ral=100"),
        (["pilot", "hpc/campaign.yaml", "--fraction", "0.05"],
         "python -m autofit.campaign pilot hpc/campaign.yaml --fraction 0.05"),
        (["resubmit", "hpc/campaign.yaml", "--stage", "source_lp", "--class", "timeout"],
         "python -m autofit.campaign resubmit hpc/campaign.yaml --stage source_lp --class timeout"),
        (["report", "hpc/campaign.yaml", "--site", "ral"],
         "python -m autofit.campaign report hpc/campaign.yaml --site ral"),
    ],
)
def test_campaign_verbs_run_autofit_on_the_cluster(cluster, args, expected):
    process = cluster["run"](*args)

    assert process.returncode == 0, process.stderr
    assert cluster["cluster"]() == [expected]
    assert len([c for c in cluster["calls"]() if c.startswith("ssh")]) == 1


def test_campaign_verbs_need_a_campaign_file(cluster):
    process = cluster["run"]("plan")
    assert process.returncode == 1
    assert "Usage" in process.stdout


@pytest.mark.parametrize(
    "args, command",
    [
        (["hold", "hpc/campaign.yaml", "123"], "scontrol hold 123"),
        (["release", "demo", "123"], "scontrol release 123"),
        (["throttle", "demo", "123", "5"], "scontrol update JobId=123 ArrayTaskThrottle=5"),
        (["update-pending", "demo", "123_4", "TimeLimit=10:00:00", "MinMemoryCPU=4096"],
         "scontrol update JobId=123_4 TimeLimit=10:00:00 MinMemoryCPU=4096"),
        (["cancel", "demo", "123"], "scancel 123"),
        (["submit", "hpc/campaign.yaml", "--stage", "source_lp", "--indices", "0-9%5"],
         "python -m autofit.campaign submit hpc/campaign.yaml --stage source_lp --indices 0-9%5"),
        (["resubmit", "hpc/campaign.yaml", "resubmit_source_lp_timeout.json"],
         "python -m autofit.campaign submit hpc/campaign.yaml "
         "--proposal campaign/demo/resubmit_source_lp_timeout.json"),
    ],
)
def test_act_runs_one_command_and_logs_it(cluster, args, command):
    process = cluster["run"]("act", *args)

    assert process.returncode == 0, process.stderr
    assert cluster["cluster"]() == [command]
    assert len([c for c in cluster["calls"]() if c.startswith("ssh")]) == 1
    (entry,) = _actions(cluster)
    assert set(entry) == {"utc", "user", "campaign", "action", "args", "exit"}
    assert entry["user"] == "tester"
    assert entry["campaign"] == "demo"
    assert entry["action"] == args[0]
    assert entry["args"] == args[2:]
    assert entry["exit"] == 0
    assert f'"action": "{args[0]}"' in process.stdout


def test_act_logs_a_failed_command_with_its_exit_status(cluster):
    _fake(cluster["bin"] / "scontrol", "exit 3\n")

    process = cluster["run"]("act", "hold", "demo", "123")

    assert process.returncode == 3
    assert _actions(cluster)[0]["exit"] == 3


def test_act_does_nothing_when_its_log_cannot_be_written(cluster):
    (cluster["remote"] / "campaign" / "demo" / "actions.log").mkdir(parents=True)

    process = cluster["run"]("act", "hold", "demo", "123")

    assert process.returncode == 1
    assert "nothing was done" in process.stderr
    assert cluster["cluster"]() == []


@pytest.mark.parametrize(
    "args, message",
    [
        (["launch", "demo", "1"], "unknown action"),
        (["hold", "demo"], "takes one job id"),
        (["hold", "demo", "abc"], "takes one job id"),
        (["hold", "demo", "1; rm -rf /"], "characters act does not pass on"),
        (["update-pending", "demo", "123", "Partition=gpu"], "may change only"),
        (["update-pending", "demo", "123", "TimeLimit"], "may change only"),
        (["throttle", "demo", "123"], "throttle takes"),
        (["resubmit", "demo", "p.json"], "needs the campaign.yaml"),
        (["submit", "demo"], "needs the campaign.yaml"),
        (["submit", "hpc/campaign.yaml", "--proposal=p.json"], "act resubmit"),
        (["submit", "hpc/campaign.yaml", "--prop", "campaign/demo/p.json"], "act resubmit"),
        (["submit", "hpc/campaign.yaml", "--stage"], "missing its value"),
        (["submit", "hpc/campaign.yaml", "--stage", "--dry-run"], "missing its value"),
        (["hold", "bad name!", "1"], "campaign name"),
    ],
)
def test_act_refuses_anything_outside_its_allowlist(cluster, args, message):
    process = cluster["run"]("act", *args)

    assert process.returncode == 1
    assert message in process.stderr
    assert cluster["cluster"]() == []
    assert not [c for c in cluster["calls"]() if c.startswith("ssh")]


def test_cancel_goes_through_act_and_is_logged(cluster):
    process = cluster["run"]("cancel", "999")

    assert process.returncode == 0, process.stderr
    assert cluster["cluster"]() == ["scancel 999"]
    assert _actions(cluster, "adhoc")[0]["action"] == "cancel"


def test_submit_passes_sbatch_arguments_quoted(cluster):
    (cluster["remote"] / "hpc" / "batch_cpu").mkdir(parents=True)

    process = cluster["run"]("submit", "cpu", "stage", "--array=0-9", "--export=ALL,SAMPLE=a b")

    assert process.returncode == 0, process.stderr
    (call,) = [c for c in cluster["calls"]() if c.startswith("ssh")]
    assert "sbatch --array=0-9 --export=ALL\\,SAMPLE=a\\ b 'stage'" in call
    assert cluster["cluster"]() == ["sbatch --array=0-9 --export=ALL,SAMPLE=a b stage"]


def test_pull_rejects_an_unknown_result_root(cluster):
    process = cluster["run"]("pull", "nope")
    assert process.returncode == 1
    assert "not one of this project's result roots" in process.stdout


@pytest.mark.parametrize(
    "rsync_exit, message",
    [(23, "not on the HPC yet, or still being written (rsync exit 23)"), (255, "ssh connection failed"), (11, "rsync exit 11")],
)
def test_logs_tell_a_missing_directory_from_a_failed_pull(cluster, rsync_exit, message):
    _fake(cluster["bin"] / "rsync", f"exit {rsync_exit}\n")

    process = cluster["run"]("logs")

    assert process.returncode == 0
    assert message in process.stdout + process.stderr
    if rsync_exit != 23:
        assert "not on the HPC yet" not in process.stdout


@pytest.fixture
def stage_project(tmp_path):
    """A project for the stage entry: a manifest and a stand-in pipeline script."""
    project = tmp_path / "proj"
    (project / "hpc").mkdir(parents=True)
    (project / "scripts").mkdir()
    (project / "hpc" / "manifest.txt").write_text("imaging lens_a\nimaging lens_b\n")
    (project / "scripts" / "fit.py").write_text(
        "import os, signal, sys, time\n"
        "open(os.environ['ARGS_OUT'], 'w').write(' '.join(sys.argv[1:]))\n"
        "if os.environ.get('FIT_WAIT_USR1'):\n"
        "    got = []\n"
        "    signal.signal(signal.SIGUSR1, lambda *_: got.append(1))\n"
        "    open(os.environ['FIT_WAIT_USR1'], 'w').close()\n"
        "    while not got:\n"
        "        time.sleep(0.05)\n"
        "    time.sleep(0.2)  # the checkpoint flush, after the stage's first wait returned\n"
        "sys.exit(int(os.environ.get('FIT_EXIT', '0')))\n"
    )

    def environment(index, fit_exit=0, **extra):
        return {
            **os.environ,
            "STAGE": "source_lp",
            "STAGE_SCRIPT": "fit.py",
            "MANIFEST": "hpc/manifest.txt",
            "CAMPAIGN": "demo",
            "CAMPAIGN_OFFSET": "0",
            "SLURM_ARRAY_TASK_ID": str(index),
            "SLURM_ARRAY_JOB_ID": "777",
            "SLURM_CPUS_PER_TASK": "4",
            "ARGS_OUT": str(tmp_path / "args.txt"),
            "FIT_EXIT": str(fit_exit),
            **extra,
        }

    def run(index, fit_exit=0, **extra):
        return subprocess.run(
            ["bash", str(STAGE)], cwd=project, env=environment(index, fit_exit, **extra),
            capture_output=True, text=True, timeout=60,
        )

    run.environment = environment
    return project, tmp_path, run


def _record(project, index):
    return project / "output" / ".campaign_tasks" / "demo" / "source_lp" / f"{index}.status.json"


def test_stage_runs_the_manifest_line_and_removes_its_record_on_success(stage_project):
    project, tmp_path, run = stage_project

    process = run(1)

    assert process.returncode == 0, process.stderr
    args = (tmp_path / "args.txt").read_text()
    assert args == "--sample=imaging --dataset=lens_b --setup=cpu --number_of_cores=auto"
    assert not _record(project, 1).exists()


def test_stage_pins_jax_to_the_cpu_and_one_thread_per_process(stage_project):
    """Numba workers (one per allocated CPU under --number_of_cores=auto) must stay
    single-threaded; BLAS_THREADS overrides the per-process count."""
    _, tmp_path, run = stage_project
    env_out = tmp_path / "env.txt"
    # A shell stand-in for the interpreter, so a site hook of the local Python cannot
    # rewrite the variables before they are read.
    python = tmp_path / "python"
    python.write_text(
        '#!/bin/bash\n'
        'echo -n "$JAX_PLATFORMS $OMP_NUM_THREADS $NUMBA_NUM_THREADS" > "$ENV_OUT"\n'
    )
    python.chmod(0o755)

    process = run(1, ENV_OUT=str(env_out), PYTHON=str(python))
    assert process.returncode == 0, process.stderr
    assert env_out.read_text() == "cpu 1 1"

    process = run(1, ENV_OUT=str(env_out), PYTHON=str(python), BLAS_THREADS="4")
    assert process.returncode == 0, process.stderr
    assert env_out.read_text() == "cpu 4 4"


def test_stage_failure_leaves_a_failed_record_the_collector_reads(stage_project):
    project, _, run = stage_project

    process = run(0, fit_exit=1)

    assert process.returncode == 1
    record = json.loads(_record(project, 0).read_text())
    assert record["state"] == "failed"
    assert record["failure_class"] == "exception"
    assert record["exit"] == 1
    assert record["job"] == {"job_id": "777", "task_id": 0, "node": None}
    assert record["schema"] == 1
    # The start time, so a failure record the fit wrote itself (later) wins.
    assert record["updated"] == record["started"]
    assert record["updated"].endswith("Z")


def test_stage_with_no_manifest_line_is_bad_input(stage_project):
    project, _, run = stage_project

    process = run(5)

    assert process.returncode == 2
    record = json.loads(_record(project, 5).read_text())
    assert record["state"] == "failed"
    assert record["failure_class"] == "bad_input"


def test_stage_task_record_is_read_by_the_autofit_collector(stage_project):
    autofit = pytest.importorskip("autofit.campaign.collector")
    project, _, run = stage_project
    run(0, fit_exit=1)

    index = autofit.scan_status(project / "output")

    assert index[("777", 0)]["state"] == "failed"


def test_stage_that_checkpoints_on_usr1_and_then_finishes_is_a_success(stage_project):
    """The pre-timeout USR1 interrupts the stage's wait; the fit's own exit 0 must win."""
    import signal
    import time

    project, tmp_path, run = stage_project
    ready = tmp_path / "fit_ready"
    process = subprocess.Popen(
        [str(STAGE)], cwd=project, env=run.environment(0, FIT_WAIT_USR1=str(ready)),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    deadline = time.time() + 30
    while not ready.exists() and time.time() < deadline:
        time.sleep(0.05)
    process.send_signal(signal.SIGUSR1)
    stdout, stderr = process.communicate(timeout=60)

    assert process.returncode == 0, stdout + stderr
    assert "Finished: exit 0" in stdout
    assert not _record(project, 0).exists()


def test_stage_is_not_a_login_shell():
    """A login shell runs ~/.bash_logout after the EXIT trap and can overwrite the status."""
    assert STAGE.read_text().splitlines()[0] == "#!/bin/bash"


def test_results_indexes_on_the_cluster_and_pulls_only_the_index(cluster):
    process = cluster["run"]("results")

    assert process.returncode == 0, process.stderr
    assert cluster["cluster"]() == [
        "python -m autofit.results index output",
        "python -m autofit.results status output",
    ]
    assert len([c for c in cluster["calls"]() if c.startswith("ssh")]) == 1
    pulls = [c for c in cluster["calls"]() if c.startswith("rsync")]
    assert len(pulls) == 2
    assert pulls[0].endswith(
        f"fakehost:{cluster['remote']}/output/.autofit_index/ {cluster['project']}/hpc/results/output/"
    )
    assert pulls[1].endswith(f"fakehost:{cluster['remote']}/inspect/ {cluster['project']}/inspect/")
    # The whole result tree is never pulled.
    assert not any(f"fakehost:{cluster['remote']}/output/ " in c for c in pulls)
    assert "--index-dir hpc/results/output" in process.stdout


def test_results_names_roots_and_rejects_unknown_ones(cluster):
    process = cluster["run"]("results", "output_sed", extra_env={"PYAUTO_PULL_DIRS": "output_sed"})
    assert process.returncode == 0, process.stderr
    assert cluster["cluster"]() == [
        "python -m autofit.results index output_sed",
        "python -m autofit.results status output_sed",
    ]

    process = cluster["run"]("results", "typo")
    assert process.returncode == 1
    assert "not one of this project's result roots" in process.stdout


def test_results_check_runs_on_the_cluster_and_pulls_the_gaps(cluster):
    (cluster["project"] / "hpc" / "library.yaml").write_text("name: lib\n")
    process = cluster["run"]("results", "check", "hpc/library.yaml")

    assert process.returncode == 0, process.stderr
    assert cluster["cluster"]() == [
        "python -m autofit.results check hpc/library.yaml --output-dir hpc/results"
    ]
    (pull,) = [c for c in cluster["calls"]() if c.startswith("rsync")]
    assert "--include=*.missing.csv" in pull and "--exclude=*" in pull
    assert pull.endswith(f"fakehost:{cluster['remote']}/hpc/results/ {cluster['project']}/hpc/results/")


def test_results_check_reports_gaps_with_exit_1_after_pulling(cluster):
    _fake(cluster["bin"] / "python", "exit 1\n")
    process = cluster["run"]("results", "check", "hpc/library.yaml")
    assert process.returncode == 1
    assert [c for c in cluster["calls"]() if c.startswith("rsync")]


def test_results_check_needs_a_library_file(cluster):
    process = cluster["run"]("results", "check")
    assert process.returncode == 1
    assert "results check <library.yaml>" in process.stdout


def test_stage_reads_a_windows_manifest(stage_project):
    project, tmp_path, run = stage_project
    (project / "hpc" / "manifest.txt").write_bytes(b"imaging lens_a\r\nimaging lens_b\r\n")

    process = run(1)

    assert process.returncode == 0, process.stderr
    args = (tmp_path / "args.txt").read_text()
    assert args == "--sample=imaging --dataset=lens_b --setup=cpu --number_of_cores=auto"


def _zip(path: Path, member="model.results"):
    import zipfile

    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(member, "done\n")


def test_pull_extracts_every_new_archive_across_all_roots(cluster):
    """`(( zip_count++ ))` returned 1 at zero and `set -e` stopped the pull after one archive."""
    project = cluster["project"]
    # As if rsync had just delivered them (the fake rsync copies nothing).
    archives = [
        project / "output" / "lens_a" / "search_a.zip",
        project / "output" / "lens_b" / "search_b.zip",
        project / "results" / "lens_c" / "search_c.zip",
    ]
    for archive in archives:
        _zip(archive)

    process = cluster["run"]("pull", extra_env={"PYAUTO_PULL_DIRS": "results"})

    assert process.returncode == 0, process.stdout + process.stderr
    for archive in archives:
        assert (archive.with_suffix("") / "model.results").is_file()
    assert "extracted 3 archive(s)" in process.stdout
    assert "Done." in process.stdout


def test_pull_full_extracts_every_new_archive(cluster):
    for name in ("search_a", "search_b"):
        _zip(cluster["remote"] / "output" / "lens" / f"{name}.zip")

    process = cluster["run"]("pull-full")

    assert process.returncode == 0, process.stdout + process.stderr
    for name in ("search_a", "search_b"):
        assert (cluster["project"] / "output" / "lens" / name / "model.results").is_file()
    assert "extracted 2 archive(s)" in process.stdout


# ---------------------------------------------------------------------------
# publish: the results site
# ---------------------------------------------------------------------------


def _today():
    import datetime

    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


@pytest.fixture
def site(cluster, tmp_path):
    """A fake rclone over a local folder standing in for the bucket."""
    bucket = tmp_path / "bucket"
    bucket.mkdir()
    rclone_log = tmp_path / "rclone.log"
    _fake(
        cluster["bin"] / "rclone",
        f'echo "rclone $* config=${{RCLONE_CONFIG:-}}" >> "{rclone_log}"\n'
        'path="${2#*:}"\n'
        f'file="{bucket}/$path"\n'
        'case "$1" in\n'
        '  cat) [ -f "$file" ] || exit 3; cat "$file" ;;\n'
        '  rcat) [ -z "${RCLONE_RCAT_EXIT:-}" ] || exit "$RCLONE_RCAT_EXIT"; mkdir -p "$(dirname "$file")"; cat > "$file" ;;\n'
        'esac\n',
    )
    projects = bucket / "pyauto-results" / "projects.json"
    return {
        "projects": projects,
        "rclone": lambda: rclone_log.read_text().splitlines() if rclone_log.exists() else [],
    }


def test_publish_builds_and_uploads_on_the_cluster(cluster, site):
    (cluster["remote"] / "wiki" / "project" / "findings").mkdir(parents=True)

    process = cluster["run"](
        "publish",
        extra_env={
            "RESULTS_SITE_TITLE": "Lens sample (v2)",
            "RESULTS_RCLONE": "rclone",
            "RESULTS_RCLONE_CONFIG": "/cluster/rclone.conf",
            "PYAUTO_PULL_DIRS": "output_sed",
        },
    )

    assert process.returncode == 0, process.stdout + process.stderr
    assert cluster["cluster"]() == [
        "python -m autofit.export publish --index-dir .autofit_site/index"
        " --site .autofit_site/site --title Lens sample (v2)"
        " --findings wiki/project/findings"
        " --upload " + _prune("rclone", "r2results:pyauto-results/proj/site") + " output output_sed"
    ]
    (ssh,) = [c for c in cluster["calls"]() if c.startswith("ssh")]
    assert "export RCLONE_CONFIG='/cluster/rclone.conf'" in ssh
    assert "--title 'Lens sample (v2)'" in ssh
    assert "publish-prune {site} rclone r2results:pyauto-results/proj/site'" in ssh
    # The projects.json upsert ran on the cluster, with the same rclone config.
    assert [c.split()[1] for c in site["rclone"]()] == ["cat", "rcat"]
    assert all(c.endswith("config=/cluster/rclone.conf") for c in site["rclone"]())
    assert json.loads(site["projects"].read_text()) == [
        {"id": "proj", "title": "Lens sample (v2)", "updated": _today()}
    ]
    assert "https://pyauto-results-site.pages.dev/proj/" in process.stdout
    # Nothing is pulled back.
    assert not [c for c in cluster["calls"]() if c.startswith("rsync")]


def test_publish_names_roots_and_leaves_out_missing_findings(cluster, site):
    process = cluster["run"]("publish", "output_sed", extra_env={"PYAUTO_PULL_DIRS": "output_sed"})

    assert process.returncode == 0, process.stdout + process.stderr
    (call,) = cluster["cluster"]()
    assert call.endswith("r2results:pyauto-results/proj/site output_sed")
    # Named roots build a partial site, so it is only copied, never synced.
    assert "--upload rclone copy {site} r2results:pyauto-results/proj/site" in call
    assert "sync" not in call
    assert "--findings" not in call
    assert "--title proj " in call
    assert "--hook" not in call
    (ssh,) = [c for c in cluster["calls"]() if c.startswith("ssh")]
    assert "RCLONE_CONFIG" not in ssh

    process = cluster["run"]("publish", "typo")
    assert process.returncode == 1
    assert "not one of this project's result roots" in process.stdout


PRUNE_SCRIPT = (
    'n=$(find "$1" -type f | wc -l); cap=$(( n / 2 > 100 ? n / 2 : 100 )); '
    'exec "$2" sync "$1" "$3" --max-delete "$cap"'
)


def _prune(rclone, dest):
    """The upload string of a full publish, as the fake python records it."""
    return f"bash -c '{PRUNE_SCRIPT}' publish-prune {{site}} {rclone} {dest}"


def test_publish_can_opt_out_of_pruning(cluster, site):
    process = cluster["run"]("publish", extra_env={"RESULTS_SITE_PRUNE": "0"})

    assert process.returncode == 0, process.stdout + process.stderr
    (call,) = cluster["cluster"]()
    assert "--upload rclone copy {site} r2results:pyauto-results/proj/site output" in call
    assert "sync" not in call


@pytest.mark.parametrize("files, cap", [(10, 100), (188, 100), (250, 125), (5061, 2530)])
def test_prune_upload_never_deletes_more_than_half_the_build(tmp_path, files, cap):
    """The full-publish upload, split as autofit.export.publish splits it, syncs the
    build into the project's own site/ with --max-delete max(100, files // 2)."""
    import shlex
    import subprocess

    built = tmp_path / "site" / "objects"
    built.mkdir(parents=True)
    for i in range(files):
        (built / f"{i}.html").touch()
    log = tmp_path / "rclone.log"
    rclone = tmp_path / "rclone"
    rclone.write_text(f'#!/bin/bash\necho "$*" > "{log}"\n')
    rclone.chmod(0o755)
    upload = (
        f"bash -c '{PRUNE_SCRIPT}' publish-prune {{site}} {rclone} r2:bucket/proj/site"
    )
    arguments = [a.replace("{site}", str(tmp_path / "site")) for a in shlex.split(upload)]

    subprocess.run(arguments, check=True)

    assert log.read_text().split() == [
        "sync", str(tmp_path / "site"), "r2:bucket/proj/site", "--max-delete", str(cap)
    ]


def test_publish_passes_the_project_hook(cluster, site):
    process = cluster["run"]("publish", extra_env={"RESULTS_SITE_HOOK": "results_site_hook:Hook"})

    assert process.returncode == 0, process.stdout + process.stderr
    (call,) = cluster["cluster"]()
    assert "--hook results_site_hook:Hook " in call


def test_publish_local_builds_here_without_ssh(cluster, site, tmp_path):
    workdir = tmp_path / "cache"
    (cluster["project"] / "wiki" / "project" / "findings").mkdir(parents=True)

    process = cluster["run"](
        "publish", "--local",
        extra_env={"RESULTS_SITE_WORKDIR": str(workdir), "RESULTS_SITE_REMOTE": "r2:bucket"},
    )

    assert process.returncode == 0, process.stdout + process.stderr
    assert not [c for c in cluster["calls"]() if c.startswith("ssh")]
    assert cluster["cluster"]() == [
        f"python -m autofit.export publish --index-dir {workdir}/index --site {workdir}/site"
        " --title proj --findings wiki/project/findings"
        " --upload " + _prune("rclone", "r2:bucket/proj/site") + " output"
    ]
    assert workdir.is_dir()
    projects = tmp_path / "bucket" / "bucket" / "projects.json"
    assert json.loads(projects.read_text())[0]["id"] == "proj"


def test_publish_updates_its_entry_and_keeps_the_others(cluster, site):
    site["projects"].parent.mkdir(parents=True)
    site["projects"].write_text(json.dumps([
        {"id": "zeta", "title": "Zeta", "updated": "2026-01-01"},
        {"id": "proj", "title": "Old title", "updated": "2026-01-01"},
        {"id": "alpha", "title": "Alpha", "updated": "2026-02-02"},
    ]))

    process = cluster["run"]("publish", extra_env={"RESULTS_SITE_TITLE": "New title"})

    assert process.returncode == 0, process.stdout + process.stderr
    assert json.loads(site["projects"].read_text()) == [
        {"id": "alpha", "title": "Alpha", "updated": "2026-02-02"},
        {"id": "proj", "title": "New title", "updated": _today()},
        {"id": "zeta", "title": "Zeta", "updated": "2026-01-01"},
    ]


def test_a_failed_projects_json_update_only_warns(cluster, site):
    process = cluster["run"]("publish", extra_env={"RCLONE_RCAT_EXIT": "5"})

    assert process.returncode == 0, process.stdout + process.stderr
    assert "projects.json was not updated" in process.stderr
    assert "https://pyauto-results-site.pages.dev/proj/" in process.stdout


def test_an_unreadable_projects_json_is_never_overwritten(cluster, site):
    _fake(cluster["bin"] / "rclone", 'case "$1" in cat) exit 1 ;; rcat) touch "$RCAT_MARK" ;; esac\n')
    mark = cluster["project"] / "rcat_ran"

    process = cluster["run"]("publish", extra_env={"RCAT_MARK": str(mark)})

    assert process.returncode == 0, process.stdout + process.stderr
    assert "projects.json was not updated" in process.stderr
    assert not mark.exists()


def test_a_failed_publish_skips_projects_json_and_fails(cluster, site):
    _fake(cluster["bin"] / "python", "exit 1\n")

    process = cluster["run"]("publish")

    assert process.returncode == 1
    assert site["rclone"]() == []
    assert "the site was not updated" in process.stderr


def test_publish_sends_local_findings_before_the_build(cluster, site):
    (cluster["project"] / "wiki" / "project" / "findings").mkdir(parents=True)

    process = cluster["run"]("publish")

    assert process.returncode == 0, process.stdout + process.stderr
    calls = [c for c in cluster["calls"]() if c.startswith(("ssh", "rsync"))]
    assert len(calls) == 3
    mkdir, send, build = calls
    assert mkdir.startswith("ssh fakehost mkdir -p") and "wiki/project/findings" in mkdir
    assert send.startswith("rsync") and "--delete" in send
    assert send.endswith(
        f"{cluster['project']}/wiki/project/findings/ "
        f"fakehost:{cluster['remote']}/wiki/project/findings/"
    )
    assert "autofit.export publish" in build


def test_publish_without_local_findings_sends_nothing(cluster, site):
    process = cluster["run"]("publish")

    assert process.returncode == 0, process.stdout + process.stderr
    assert not [c for c in cluster["calls"]() if c.startswith("rsync")]
    assert len([c for c in cluster["calls"]() if c.startswith("ssh")]) == 1


def test_publish_stops_when_the_findings_are_not_sent(cluster, site):
    (cluster["project"] / "wiki" / "project" / "findings").mkdir(parents=True)
    _fake(cluster["bin"] / "rsync", "exit 12\n")

    process = cluster["run"]("publish")

    assert process.returncode == 1
    assert "was not sent" in process.stderr
    assert cluster["cluster"]() == []
