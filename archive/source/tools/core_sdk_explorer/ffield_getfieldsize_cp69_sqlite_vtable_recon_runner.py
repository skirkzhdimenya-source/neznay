#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
SOURCE_COMMIT = "9c2aa4d802cf6b128687f63f19f8bb7666ce67e5"
SOURCE_PATH = "archive/source/tools/core_sdk_explorer/ffield_opaque_tail_getfieldsize_cp69_sqlite_vtable_recon.py"
SOURCE_BLOB = "47a764210ed9f509c0543094c33dc3a77d3dcf8d"
EXPECTED_J_BLOB = "14e89f27bdb478bc3e0357b42366823d5b2cc785"
TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = pathlib.Path(tempfile.gettempdir())
WORK = pathlib.Path(tempfile.mkdtemp(prefix=f"sp_cp69_vtable_recon_{TAG}_"))
SOURCE = WORK / "ffield_opaque_tail_getfieldsize_cp69_sqlite_vtable_recon.py"
REPORT = TMP / f"SilverPalace_FProperty_GetFieldSize_VTable_Recon_CP69_{TAG}.txt"
TERMINAL = TMP / f"SilverPalace_FProperty_GetFieldSize_VTable_Recon_CP69_Terminal_{TAG}.txt"
RECEIPT = TMP / f"SilverPalace_FProperty_GetFieldSize_VTable_Recon_CP69_Finalization_{TAG}.txt"
EVENTS = []
ARCHIVED = []
PROBE_EXIT_STATUS = "NOT_RUN"
GITHUB_ARCHIVE_STATUS = "NOT_ATTEMPTED"


def emit(value=""):
    line = str(value)
    print(line, flush=True)
    EVENTS.append(line)


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def run(args, label, env=None, check=False, timeout=30):
    env = os.environ if env is None else env
    emit(f"{label}_COMMAND=" + " ".join(str(x) for x in args))
    command = list(args)
    if command and command[0] == "gh" and env and env.get("FAKE_GH_SCRIPT"):
        command = [sys.executable, "-S", env["FAKE_GH_SCRIPT"], *command[1:]]
    timed_out = False
    try:
        proc = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, timeout=timeout)
        output = proc.stdout or b""
        return_code = proc.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        output = exc.stdout or b""
        if isinstance(output, str):
            output = output.encode("utf-8", "replace")
        return_code = 124
        emit(f"{label}_TIMEOUT_LIMIT_SECONDS={timeout}")
        emit(f"{label}_TIMED_OUT=YES")
    try:
        display = output.decode("utf-8")
    except UnicodeDecodeError:
        display = f"<binary output: {len(output)} bytes sha256={sha256(output)}>"
    emit(f"{label}_EXIT={return_code}")
    if display:
        for line in display.rstrip("\n").splitlines():
            emit(line)
    if check and return_code:
        reason = f"timed out after {timeout} seconds" if timed_out else f"failed with exit {return_code}"
        raise RuntimeError(f"{label} {reason}")
    return return_code, output


def gh(args, label, env=None, check=True):
    env = os.environ if env is None else env
    command = ["gh", "api", *args]
    if env and env.get("FAKE_GH_SCRIPT"):
        command = [sys.executable, "-S", env["FAKE_GH_SCRIPT"], *command[1:]]
    proc = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=30)
    if proc.returncode:
        error = proc.stderr.decode("utf-8", "replace").strip()
        emit(f"{label}_EXIT={proc.returncode}")
        if error:
            emit(f"{label}_ERROR={error}")
        if check:
            raise RuntimeError(f"{label} failed: {error}")
        return None, proc.returncode, error
    return proc.stdout, 0, ""


def repo_state(env=None, label="REPOSITORY"):
    root_raw, rc, error = gh([f"repos/{REPO}/contents?ref={BRANCH}"], label+"_ROOT", env, False)
    if rc:
        raise RuntimeError(f"{label}: unable to read root: {error}")
    j_raw, rc, error = gh([f"repos/{REPO}/contents/j.txt?ref={BRANCH}"], label+"_J_TXT", env, False)
    if rc:
        raise RuntimeError(f"{label}: unable to read j.txt: {error}")
    tree_raw, rc, error = gh([f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"], label+"_TREE", env, False)
    if rc:
        raise RuntimeError(f"{label}: unable to read recursive tree: {error}")
    root = json.loads(root_raw)
    j = json.loads(j_raw)
    tree = json.loads(tree_raw)
    names = sorted(item["name"] for item in root)
    state = {"root_entries": names, "j_txt_blob": j.get("sha"),
             "tree_entries": len(tree.get("tree", [])), "tree_truncated": tree.get("truncated")}
    emit(f"{label}_ROOT_ENTRIES={names}")
    emit(f"{label}_J_TXT_BLOB={state['j_txt_blob']}")
    emit(f"{label}_TREE_ENTRIES={state['tree_entries']}")
    emit(f"{label}_TREE_TRUNCATED={str(state['tree_truncated']).lower()}")
    valid = names == ["archive", "j.txt"] and state["j_txt_blob"] == EXPECTED_J_BLOB and state["tree_truncated"] is False
    emit(f"{label}_INVARIANTS={'PASS' if valid else 'FAIL'}")
    if not valid:
        raise RuntimeError(f"{label}: repository invariants failed")
    return state


def raw_readback(remote, expected, label, env=None):
    endpoint = f"repos/{REPO}/contents/{remote}?ref={BRANCH}"
    last_error = ""
    for attempt in range(1, 4):
        data, rc, error = gh(["-H", "Accept: application/vnd.github.raw", endpoint],
                             f"{label}_READBACK_{attempt}", env, False)
        if rc == 0:
            if data != expected:
                raise RuntimeError(f"{label}: byte-for-byte readback mismatch")
            return
        if "404" not in error:
            raise RuntimeError(f"{label}: readback API failure: {error}")
        last_error = error
        if attempt < 3:
            time.sleep(0.1)
    raise RuntimeError(f"{label}: permanent readback 404 after retries: {last_error}")


def archive_file(file_path, label, env=None):
    data = pathlib.Path(file_path).read_bytes()
    remote = f"archive/reports/probes/{pathlib.Path(file_path).name}"
    endpoint = f"repos/{REPO}/contents/{remote}?ref={BRANCH}"
    existing, rc, error = gh([endpoint], f"{label}_EXISTENCE", env, False)
    local_blob = git_blob(data)
    if rc == 0:
        remote_blob = json.loads(existing).get("sha")
        if remote_blob != local_blob:
            raise RuntimeError(f"{label}: refusing conflicting existing path {remote}")
        raw_readback(remote, data, label+"_EXISTING", env)
        commit = "ALREADY_PRESENT"
        status = "ALREADY_PRESENT_IDENTICAL"
    else:
        if "404" not in error:
            raise RuntimeError(f"{label}: unexpected existence lookup failure: {error}")
        emit(f"{label}_NOT_FOUND=EXPECTED")
        payload = {"message": f"Archive Silver Palace CP69 SQLite reconnaissance {pathlib.Path(file_path).name}",
                   "content": base64.b64encode(data).decode("ascii"), "branch": BRANCH}
        payload_path = WORK / f"{label.lower()}_payload.json"
        payload_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        uploaded, _, _ = gh(["--method", "PUT", f"repos/{REPO}/contents/{remote}",
                             "--input", str(payload_path)], f"{label}_UPLOAD", env, True)
        response = json.loads(uploaded)
        remote_blob = response.get("content", {}).get("sha")
        if remote_blob != local_blob:
            raise RuntimeError(f"{label}: Git blob mismatch {remote_blob} != {local_blob}")
        commit = response.get("commit", {}).get("sha")
        raw_readback(remote, data, label, env)
        status = "UPLOADED_AND_VERIFIED"
    record = {"path": remote, "blob": local_blob, "bytes": len(data),
              "sha256": sha256(data), "commit": commit, "status": status}
    ARCHIVED.append(record)
    emit(f"{label}_ARCHIVE_PATH={remote}")
    emit(f"{label}_ARCHIVE_BLOB={local_blob}")
    emit(f"{label}_ARCHIVE_BYTES={len(data)}")
    emit(f"{label}_ARCHIVE_STATUS={status}")
    emit(f"{label}_READBACK=VERIFIED")
    return record


def diagnostic_report(reason):
    if REPORT.exists():
        return
    REPORT.write_text("\n".join([
        "SILVER PALACE CP69 SQLITE INPUT CONTRACT RECONNAISSANCE",
        f"CP69_RECON_TAG={TAG}",
        "SCOUT_STATUS=PRECHECK_OR_SCOUT_FAILURE",
        f"ERROR={reason}",
        "MODE=CP37_CP38_SQLITE_READ_ONLY",
        "NO_DATABASE_WRITES=YES", "NO_CORE_READS=YES",
        "NO_IDA_ACCESS=YES", "NO_LIVE_PROCESS_ACCESS=YES",
        "NO_GAME_MEMORY_WRITES=YES",
    ]) + "\\n", encoding="utf-8")


FAKE_GH = r'''#!/usr/bin/env python3
import json, os, pathlib, sys, base64, hashlib
state_path = pathlib.Path(os.environ["FAKE_GH_STATE"])
state = json.loads(state_path.read_text())
args = sys.argv[1:]
def fail(code, message):
    sys.stderr.write(message + "\n")
    raise SystemExit(code)
if args[:2] == ["auth", "status"]:
    if os.environ.get("FAKE_GH_AUTH") == "fail":
        fail(1, "not logged in")
    print("logged in"); raise SystemExit(0)
if not args or args[0] != "api": fail(2, "unsupported gh command")
a = args[1:]; method="GET"; input_file=None; raw=False; endpoint=None; i=0
while i < len(a):
    if a[i] == "--method": method=a[i+1]; i+=2
    elif a[i] == "--input": input_file=a[i+1]; i+=2
    elif a[i] == "-H": raw="application/vnd.github.raw" in a[i+1]; i+=2
    else: endpoint=a[i]; i+=1
if endpoint is None: fail(2, "missing endpoint")
if endpoint == "repos/skirkzhdimenya-source/neznay":
    print(json.dumps({"default_branch":"main"})); raise SystemExit(0)
if method == "PUT":
    if os.environ.get("FAKE_GH_PUT_FAIL") == "500": fail(1,"HTTP 500: injected upload failure")
    payload=json.loads(pathlib.Path(input_file).read_text())
    remote=endpoint.split("/contents/",1)[1]
    content=base64.b64decode(payload["content"])
    files=state.setdefault("files",{})
    if remote in files: fail(1,"HTTP 409: already exists")
    files[remote]=content.hex(); state_path.write_text(json.dumps(state))
    blob=hashlib.sha1(b"blob "+str(len(content)).encode()+b"\0"+content).hexdigest()
    print(json.dumps({"content":{"sha":blob},"commit":{"sha":"fake-commit"}})); raise SystemExit(0)
if endpoint == "repos/skirkzhdimenya-source/neznay/contents?ref=main":
    items=[{"name":"archive"},{"name":"oops"},{"name":"j.txt"}] if state.get("bad_root") else [{"name":"archive"},{"name":"j.txt"}]
    print(json.dumps(items)); raise SystemExit(0)
if endpoint == "repos/skirkzhdimenya-source/neznay/contents/j.txt?ref=main":
    print(json.dumps({"sha":state.get("j_blob","14e89f27bdb478bc3e0357b42366823d5b2cc785")})); raise SystemExit(0)
if endpoint == "repos/skirkzhdimenya-source/neznay/git/trees/main?recursive=1":
    print(json.dumps({"truncated":bool(state.get("truncated",False)),"tree":[{}]})); raise SystemExit(0)
if endpoint.startswith("repos/skirkzhdimenya-source/neznay/contents/"):
    remote=endpoint.split("/contents/",1)[1].split("?ref=",1)[0]
    if state.get("api_fail") and not raw: fail(1,"HTTP 500: injected API failure")
    if raw:
        count=state.setdefault("readback_counts",{}).get(remote,0)+1
        state["readback_counts"][remote]=count; state_path.write_text(json.dumps(state))
        if state.get("permanent_404") or (state.get("transient_404") and count==1):
            fail(1,"HTTP 404: injected readback delay")
        if remote not in state.setdefault("files",{}): fail(1,"HTTP 404: Not Found")
        data=bytes.fromhex(state["files"][remote])
        if state.get("mismatch"): data+=b"mismatch"
        sys.stdout.buffer.write(data); raise SystemExit(0)
    if remote not in state.setdefault("files",{}): fail(1,"HTTP 404: Not Found")
    data=bytes.fromhex(state["files"][remote])
    blob=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
    print(json.dumps({"sha":blob})); raise SystemExit(0)
fail(1,"HTTP 404: unsupported endpoint")
'''


def fake_state(root, **updates):
    state = {"files": {}, "j_blob": EXPECTED_J_BLOB, "truncated": False, "readback_counts": {}}
    state.update(updates)
    path = root / "state.json"
    path.write_text(json.dumps(state), encoding="utf-8")
    return path


def fake_env(root, state_path, **updates):
    env = dict(os.environ)
    env.update(updates)
    env["FAKE_GH_STATE"] = str(state_path)
    env["FAKE_GH_SCRIPT"] = str(root / "gh_fake.py")
    return env


def fake_gh_self_test():
    cases = 0
    with tempfile.TemporaryDirectory(prefix="cp69_fakegh_") as tmp:
        root = pathlib.Path(tmp)
        gh_logic = root / "gh_fake.py"
        gh_logic.write_text(FAKE_GH, encoding="utf-8")
        sample = root / "sample.txt"
        sample.write_bytes(b"CP69 fake archive test\n")
        remote = f"archive/reports/probes/{sample.name}"

        state = fake_state(root)
        env = fake_env(root, state)
        rc, _ = run(["gh", "auth", "status"], "FAKE_AUTH", env)
        if rc: raise RuntimeError("fake-gh auth happy path failed")
        repo_state(env, "FAKE_REPO_STATE"); cases += 1

        archive_file(sample, "FAKE_NEW", env)
        repo_state(env, "FAKE_AFTER_UPLOAD"); cases += 1

        archive_file(sample, "FAKE_IDENTICAL", env); cases += 1

        state = fake_state(root, files={remote: b"different".hex()})
        env = fake_env(root, state)
        try:
            archive_file(sample, "FAKE_CONFLICT", env)
            raise RuntimeError("conflicting archive unexpectedly passed")
        except RuntimeError as exc:
            if "refusing conflicting" not in str(exc): raise
        cases += 1

        state = fake_state(root, transient_404=True)
        env = fake_env(root, state)
        archive_file(sample, "FAKE_TRANSIENT_404", env); cases += 1

        state = fake_state(root, permanent_404=True)
        env = fake_env(root, state)
        try:
            archive_file(sample, "FAKE_PERMANENT_404", env)
            raise RuntimeError("permanent readback 404 unexpectedly passed")
        except RuntimeError as exc:
            if "permanent readback 404" not in str(exc): raise
        cases += 1

        state = fake_state(root, api_fail=True)
        env = fake_env(root, state)
        try:
            archive_file(sample, "FAKE_NON_404", env)
            raise RuntimeError("non-404 API failure unexpectedly passed")
        except RuntimeError as exc:
            if "unexpected existence lookup failure" not in str(exc): raise
        cases += 1

        state = fake_state(root, files={}, upload_failure=True)
        env = fake_env(root, state, FAKE_GH_PUT_FAIL="500")
        try:
            archive_file(sample, "FAKE_UPLOAD_FAILURE", env)
            raise RuntimeError("non-404 upload failure unexpectedly passed")
        except RuntimeError as exc:
            if "FAKE_UPLOAD" not in str(exc): raise
        cases += 1

        state = fake_state(root, mismatch=True)
        env = fake_env(root, state)
        try:
            archive_file(sample, "FAKE_MISMATCH", env)
            raise RuntimeError("byte mismatch unexpectedly passed")
        except RuntimeError as exc:
            if "byte-for-byte" not in str(exc): raise
        cases += 1

        state = fake_state(root, truncated=True)
        env = fake_env(root, state)
        try:
            repo_state(env, "FAKE_TRUNCATED_TREE")
            raise RuntimeError("truncated tree unexpectedly passed")
        except RuntimeError as exc:
            if "invariants failed" not in str(exc): raise
        cases += 1

        state = fake_state(root, bad_root=True)
        env = fake_env(root, state)
        try:
            repo_state(env, "FAKE_BAD_ROOT")
            raise RuntimeError("bad root unexpectedly passed")
        except RuntimeError as exc:
            if "invariants failed" not in str(exc): raise
        cases += 1

        state = fake_state(root)
        env = fake_env(root, state, FAKE_GH_AUTH="fail")
        rc, _ = run(["gh", "auth", "status"], "FAKE_AUTH_FAILURE", env)
        if rc == 0: raise RuntimeError("unauthenticated case unexpectedly passed")
        cases += 1

        # A failed probe must remain distinct from a successful archive.
        state = fake_state(root)
        env = fake_env(root, state)
        failed_report = root / "probe_failed.txt"
        failed_log = root / "probe_failed_terminal.txt"
        failed_report.write_text("diagnostic failure report\n", encoding="utf-8")
        failed_log.write_text("PROBE_EXIT_STATUS=1\n", encoding="utf-8")
        simulated_probe_status = 1
        archived_before_failed_probe = len(ARCHIVED)
        archive_file(failed_report, "FAKE_PROBE_FAILURE_REPORT", env)
        archive_file(failed_log, "FAKE_PROBE_FAILURE_TERMINAL", env)
        simulated_archive_status = (
            "SUCCESS" if len(ARCHIVED) == archived_before_failed_probe + 2
            and {pathlib.Path(item["path"]).name for item in ARCHIVED[-2:]}
                == {failed_report.name, failed_log.name}
            else "FAILED"
        )
        if simulated_probe_status != 1 or simulated_archive_status != "SUCCESS":
            raise RuntimeError("probe/archive status channels were conflated")
        cases += 1

    ARCHIVED.clear()
    emit("CP69_FAKE_GH_TESTS=PASS")
    emit(f"CP69_FAKE_GH_CASES={cases}")


def main():
    global PROBE_EXIT_STATUS, GITHUB_ARCHIVE_STATUS
    parser = argparse.ArgumentParser(description="Pinned CP69 read-only CP37/CP38 vtable inventory reconnaissance runner")
    parser.add_argument("--cp37", default=str(pathlib.Path.home()/"SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"))
    parser.add_argument("--cp38", default=str(pathlib.Path.home()/"SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"))
    args = parser.parse_args()
    emit(f"CP69_RECON_TAG={TAG}")
    emit("ROADMAP_ITEM=2_FField_FProperty")
    emit("MODE=OFFLINE_CP37_CP38_SQLITE_READ_ONLY")
    emit("NO_DATABASE_WRITES=YES"); emit("NO_CORE_READS=YES"); emit("NO_IDA_ACCESS=YES")
    emit("NO_LIVE_PROCESS_ACCESS=YES"); emit("NO_GAME_MEMORY_WRITES=YES")
    emit(f"CP37_PATH={args.cp37}")
    emit(f"CP38_PATH={args.cp38}")

    try:
        if not pathlib.Path(args.cp37).is_file():
            raise RuntimeError(f"CP37 SQLite file not found: {args.cp37}")
        if not pathlib.Path(args.cp38).is_file():
            raise RuntimeError(f"CP38 SQLite file not found: {args.cp38}")
        run(["gh", "auth", "status"], "GITHUB_AUTH", check=True)
        repository, rc, error = gh([f"repos/{REPO}"], "REPOSITORY_METADATA", check=False)
        if rc or json.loads(repository).get("default_branch") != BRANCH:
            raise RuntimeError(f"repository default branch check failed: {error}")
        repo_state(label="PREFLIGHT")
        fake_gh_self_test()
        url = f"https://raw.githubusercontent.com/{REPO}/{SOURCE_COMMIT}/{SOURCE_PATH}"
        run(["curl", "--fail", "--location", "--silent", "--show-error", "--retry", "2",
             "--connect-timeout", "20", url, "--output", str(SOURCE)],
            "DOWNLOAD_CP69_RECON_SOURCE", check=True)
        data = SOURCE.read_bytes()
        actual_blob = git_blob(data)
        emit(f"CP69_RECON_SOURCE_GIT_BLOB={actual_blob}")
        if actual_blob != SOURCE_BLOB:
            raise RuntimeError(f"source blob mismatch: {actual_blob} != {SOURCE_BLOB}")
        emit("CP69_RECON_SOURCE_PIN=VERIFIED")
        run([sys.executable, "-m", "py_compile", str(pathlib.Path(__file__).resolve()), str(SOURCE)],
            "PY_COMPILE", check=True)
        emit("PY_COMPILE=PASS")
        run([sys.executable, "-S", str(SOURCE), "--self-test"],
            "CP69_RECON_SELF_TEST", check=True, timeout=180)
        recon_timeout = 900
        emit(f"CP69_RECON_TIMEOUT_LIMIT_SECONDS={recon_timeout}")
        emit("CP69_RECON_PROGRESS=STARTED; hashing, quick_check and metadata inventory of CP37/CP38")
        audit_args = [
            sys.executable, "-S", str(SOURCE),
            "--cp37", args.cp37,
            "--cp38", args.cp38,
            "--report", str(REPORT),
        ]
        PROBE_EXIT_STATUS, _ = run(audit_args, "CP69_SQLITE_RECON", timeout=recon_timeout)
        if not REPORT.is_file() or REPORT.stat().st_size == 0:
            diagnostic_report(f"CP69 SQLite reconnaissance exit={PROBE_EXIT_STATUS}; no report produced")
        GITHUB_ARCHIVE_STATUS = "PENDING"
    except Exception as exc:
        emit(f"CP69_RECON_RUNNER_ERROR={type(exc).__name__}: {exc}")
        diagnostic_report(f"{type(exc).__name__}: {exc}")

    try:
        diagnostic_report("CP69 reconnaissance did not reach report creation")
        repo_state(label="PRE_ARCHIVE")
        archive_file(REPORT, "CP69_RECON_REPORT")
        TERMINAL.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")
        archive_file(TERMINAL, "CP69_RECON_TERMINAL")
        RECEIPT.write_text("\n".join([
            "SILVER PALACE CP69 SQLITE RECON FINALIZATION RECEIPT",
            f"CP69_RECON_TAG={TAG}",
            f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}",
            f"GITHUB_ARCHIVE_STATUS={'SUCCESS' if len(ARCHIVED) >= 2 else 'PARTIAL_OR_FAILED'}",
            f"REPORT={REPORT.name}", f"TERMINAL={TERMINAL.name}",
            "MODE=CP37_CP38_SQLITE_READ_ONLY",
            "NO_DATABASE_WRITES=YES", "NO_CORE_READS=YES", "NO_IDA_ACCESS=YES",
            "NO_LIVE_PROCESS_ACCESS=YES", "NO_GAME_MEMORY_WRITES=YES",
            *("ARCHIVED="+json.dumps(item, sort_keys=True) for item in ARCHIVED),
        ]) + "\n", encoding="utf-8")
        archive_file(RECEIPT, "CP69_RECON_RECEIPT")
        final = repo_state(label="FINAL")
        GITHUB_ARCHIVE_STATUS = "SUCCESS" if (
            final["root_entries"] == ["archive", "j.txt"]
            and final["j_txt_blob"] == EXPECTED_J_BLOB
            and final["tree_truncated"] is False
            and len(ARCHIVED) == 3
        ) else "FAILED"
    except Exception as exc:
        GITHUB_ARCHIVE_STATUS = "FAILED"
        emit(f"GITHUB_ARCHIVE_ERROR={type(exc).__name__}: {exc}")

    emit(f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}")
    emit(f"GITHUB_ARCHIVE_STATUS={GITHUB_ARCHIVE_STATUS}")
    emit(f"REPORT_PATH={REPORT}")
    emit(f"TERMINAL_PATH={TERMINAL}")
    emit(f"RECEIPT_PATH={RECEIPT}")
    emit(f"ARCHIVED_FILE_COUNT={len(ARCHIVED)}")
    if PROBE_EXIT_STATUS != 0: raise SystemExit(1)
    if GITHUB_ARCHIVE_STATUS != "SUCCESS": raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"CP69_FATAL={type(exc).__name__}: {exc}", file=sys.stderr)
        raise
