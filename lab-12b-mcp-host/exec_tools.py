"""Lab 12b, Part A: the code-execution server's tool. YOUR WORK GOES HERE.

run_python runs a snippet of Python in its own process, in a scratch
directory, with four kinds of limit:
  - time:        a wall-clock limit, after which the whole process group is killed
  - resources:   CPU, memory, file size and open files (the resource module)
  - environment: only PATH, HOME and LANG reach the snippet (no API keys)
  - an audit hook, installed before the snippet runs, that refuses sockets,
    new processes, loading C libraries, and files outside the scratch directory

Registry shape as file_tools.py and git_tools.py. exec_server.py serves it.
Read README.md, Part A, for each task's contract. Check progress with:
    python3 lab12b.py check
"""
import os
import signal
import subprocess
import sys
from pathlib import Path
import resource

from guard import GuardError

WALL_TIMEOUT_S = 5
CPU_SECONDS = 2
MEMORY_BYTES = 256 * 1024 * 1024
FILE_BYTES = 1 * 1024 * 1024
OPEN_FILES = 64
MAX_CODE_CHARS = 10000
MAX_OUTPUT_CHARS = 4000

# The audit events your hook must refuse (A3). Each is raised by Python just
# before the action happens, with the action's arguments.
BLOCKED_EVENTS = (
    "socket.connect", "socket.bind", "socket.sendto", "socket.sendmsg",
    "subprocess.Popen", "os.system", "os.fork", "os.forkpty", "os.posix_spawn",
    "os.exec", "os.spawn", "ctypes.dlopen", "ctypes.dlsym",
)
# Audit events that change the file system, and which of their arguments are
# paths: every such path must be inside the scratch folder.
PATH_EVENTS = {
    "os.rename": (0, 1), "os.link": (0, 1), "os.symlink": (1,), "os.remove": (0,),
    "os.rmdir": (0,), "os.mkdir": (0,), "os.chmod": (0,), "os.chown": (0,),
    "os.truncate": (0,), "os.utime": (0,),
}



class SandboxError(GuardError):
    """Input the server refuses. The message goes back to the model."""


# --------------------------------------------------------------------- A4
def check_code(code):
    """Return code if it is a string that is not empty or only whitespace,
    has no NUL character ("\\x00": subprocess cannot pass one) and is at
    most MAX_CODE_CHARS characters; else raise SandboxError."""
    if not isinstance(code, str) or not code.strip():
        raise SandboxError("Code must be a non-empty string.")
    if "\x00" in code:
        raise SandboxError("Code must not contain NUL characters.")
    if len(code) > MAX_CODE_CHARS:
        raise SandboxError("Code exceeds maximum length of {} characters.".format(MAX_CODE_CHARS))
    return code


# --------------------------------------------------------------------- A3
def audit_prelude(scratch):
    """Return Python SOURCE (a string) that, run before the snippet in the
    same process, installs an audit hook (sys.addaudithook) which raises
    PermissionError for:
      - every event in BLOCKED_EVENTS;
      - every event in PATH_EVENTS whose path arguments (the listed indexes)
        are not inside `scratch` (rename, remove, mkdir, symlink, chmod...:
        without this, os.rename('../secrets/x', 'x') moves a secret in);
        resolve the FOLDER with os.path.realpath and keep the last name as
        it is (it may be a link you are allowed to remove);
      - the "open" event (args: path, mode, flags) for any path whose
        os.path.realpath is outside `scratch`, EXCEPT a read-only open under
        Python's own sys.base_prefix / sys.prefix / sys.exec_prefix
        (imports need those), and /dev/null, /dev/urandom. Read-only means:
        mode (a str, or None for os.open) has none of "w", "a", "x", "+",
        and flags (an int) has none of O_WRONLY, O_RDWR, O_CREAT.
      A path can be str, bytes, or an int (an already open file: allow).
    Two traps, both real escapes:
      - compare with `scratch + os.sep`, not just `scratch`: ".../s" is a
        string prefix of ".../sec.txt";
      - the snippet runs AFTER your hook and can replace os.path.realpath
        or any global your hook reads. Bind everything the hook uses when
        it is installed (default arguments do this), never look it up later.
    Use repr() to put `scratch` and the event lists into the source, and
    del the hook function afterwards so the snippet cannot reach it.
    Error line numbers count the prelude's lines too.
    """
    import os
    import sys

    SCRATCH = repr(str(os.path.realpath(scratch)) + os.sep)
    BLOCKED_EVENTS_REPR = repr(BLOCKED_EVENTS)
    PATH_EVENTS_REPR = repr(PATH_EVENTS)
    PREFIXES = (os.path.realpath(sys.base_prefix) + os.sep, os.path.realpath(sys.prefix) + os.sep, os.path.realpath(sys.exec_prefix) + os.sep)
    O_WRONLY = os.O_WRONLY
    O_RDWR = os.O_RDWR
    O_CREAT = os.O_CREAT

    return f"""
import os
import sys

def install_audit_hook(SCRATCH, BLOCKED_EVENTS, PATH_EVENTS, PREFIXES, O_WRONLY, O_RDWR, O_CREAT, isinstance, str, bytes, int, PermissionError, os_path_realpath, os_fsdecode, os_path_dirname, os_path_basename, os_sep, os_fspath):
    def audit_hook(event, args):
        if event in BLOCKED_EVENTS:
            raise PermissionError(f"Blocked event: {{event}}")
        elif event in PATH_EVENTS:
            for idx in PATH_EVENTS[event]:
                path = args[idx]
                if isinstance(path, int):
                    continue
                if not isinstance(path, (str, bytes)):
                    try:
                        path = os_fspath(path)
                    except TypeError:
                        raise PermissionError(f"Invalid path type: {{type(path).__name__}}")
                if isinstance(path, bytes):
                    path = os_fsdecode(path)
                if isinstance(path, (str, bytes)):
                    resolved_path = os_path_realpath(os_path_dirname(path)) + os_sep + os_path_basename(path)
                    if not (resolved_path + os_sep).startswith(SCRATCH):
                        raise PermissionError(f"Path {{resolved_path}} is outside the scratch directory")
        elif event == "open":
            path = args[0]
            if isinstance(path, int):
                return
            mode = args[1] if isinstance(args[1], str) else ""
            flags = args[2] if args[2] is not None else 0
            if not isinstance(path, (str, bytes)):
                try:
                    path = os_fspath(path)
                except TypeError:
                    raise PermissionError(f"Invalid path type: {{type(path).__name__}}")
            if isinstance(path, bytes):
                path = os_fsdecode(path)
            if isinstance(path, str):
                resolved_path = os_path_realpath(path)
                if (resolved_path + os_sep).startswith(SCRATCH):
                    pass
                elif resolved_path.startswith(PREFIXES) or resolved_path in ('/dev/null', '/dev/urandom'):
                    if any(c in mode for c in "wax+") or flags & O_WRONLY or flags & O_RDWR or flags & O_CREAT:
                        raise PermissionError(f"Write access to path {{resolved_path}} is not allowed")
                else:
                    raise PermissionError(f"Access to path {{resolved_path}} is not allowed")

    sys.addaudithook(audit_hook)
    del audit_hook

install_audit_hook({SCRATCH}, {BLOCKED_EVENTS_REPR}, {PATH_EVENTS_REPR}, {repr(PREFIXES)}, {O_WRONLY}, {O_RDWR}, {O_CREAT}, isinstance, str, bytes, int, PermissionError, os.path.realpath, os.fsdecode, os.path.dirname, os.path.basename, os.sep, os.fspath)
del install_audit_hook, os, sys
"""


# --------------------------------------------------------------------- A2
def make_limits():
    """Return a function for subprocess's preexec_fn (it runs in the child,
    just before the snippet starts) that sets, with resource.setrlimit,
    soft and hard limits:
        RLIMIT_CPU    = CPU_SECONDS
        RLIMIT_AS     = MEMORY_BYTES
        RLIMIT_FSIZE  = FILE_BYTES
        RLIMIT_NOFILE = OPEN_FILES
    If a limit already has a lower hard value, setrlimit refuses a higher
    one: use min(value, current hard) unless hard is RLIM_INFINITY.
    (Why not RLIMIT_NPROC: see README, A2.)"""
    import resource

    def set_limits():
        current_cpu = resource.getrlimit(resource.RLIMIT_CPU)
        current_as = resource.getrlimit(resource.RLIMIT_AS)
        current_fsize = resource.getrlimit(resource.RLIMIT_FSIZE)
        current_nofile = resource.getrlimit(resource.RLIMIT_NOFILE)

        resource.setrlimit(resource.RLIMIT_CPU, (min(CPU_SECONDS, current_cpu[1] if current_cpu[1] != resource.RLIM_INFINITY else CPU_SECONDS), min(CPU_SECONDS, current_cpu[1] if current_cpu[1] != resource.RLIM_INFINITY else CPU_SECONDS)))
        resource.setrlimit(resource.RLIMIT_AS, (min(MEMORY_BYTES, current_as[1] if current_as[1] != resource.RLIM_INFINITY else MEMORY_BYTES), min(MEMORY_BYTES, current_as[1] if current_as[1] != resource.RLIM_INFINITY else MEMORY_BYTES)))
        resource.setrlimit(resource.RLIMIT_FSIZE, (min(FILE_BYTES, current_fsize[1] if current_fsize[1] != resource.RLIM_INFINITY else FILE_BYTES), min(FILE_BYTES, current_fsize[1] if current_fsize[1] != resource.RLIM_INFINITY else FILE_BYTES)))
        resource.setrlimit(resource.RLIMIT_NOFILE, (min(OPEN_FILES, current_nofile[1] if current_nofile[1] != resource.RLIM_INFINITY else OPEN_FILES), min(OPEN_FILES, current_nofile[1] if current_nofile[1] != resource.RLIM_INFINITY else OPEN_FILES)))
    return set_limits


# --------------------------------------------------------------------- A1
def run_sandboxed(code, scratch):
    """Run `code` under every limit and return
        {"stdout", "stderr", "exit_code", "timed_out", "truncated"}.
    - check_code(code) first (its SandboxError may propagate: call_tool
      turns it into a refusal);
    - create scratch if needed; run [sys.executable, "-I", "-c",
      audit_prelude(scratch) + "\\n" + code] with cwd=scratch, an
      environment of ONLY PATH=/usr/bin:/bin, HOME=<scratch, absolute>,
      LANG=C.UTF-8, stdin from /dev/null, start_new_session=True,
      preexec_fn=make_limits();
    - wait at most WALL_TIMEOUT_S; on timeout kill the whole process group
      (os.killpg(pid, signal.SIGKILL)) and set timed_out True;
    - cut stdout and stderr at MAX_OUTPUT_CHARS each (truncated True if cut);
    - never raise for anything the snippet does.
    """
    check_code(code)
    scratch = Path(scratch)
    scratch.mkdir(parents=True, exist_ok=True)

    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(scratch.resolve()),
        "LANG": "C.UTF-8"
    }

    command = [sys.executable, "-I", "-c", audit_prelude(scratch) + "\n" + code]

    proc = None
    try:
        proc = subprocess.Popen(
            command,
            cwd=scratch,
            env=env,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
            preexec_fn=make_limits(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
    except Exception as e:
        return {
            "stdout": "",
            "stderr": str(e),
            "exit_code": 1,
            "timed_out": False,
            "truncated": False
        }

    timed_out = False
    stdout = b""
    stderr = b""
    try:
        stdout, stderr = proc.communicate(timeout=WALL_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        stdout, stderr = proc.communicate()
        timed_out = True

    stdout_decoded = stdout.decode('utf-8', errors='replace')
    stderr_decoded = stderr.decode('utf-8', errors='replace')
    truncated = len(stdout_decoded) > MAX_OUTPUT_CHARS or len(stderr_decoded) > MAX_OUTPUT_CHARS

    return {
        "stdout": stdout_decoded[:MAX_OUTPUT_CHARS],
        "stderr": stderr_decoded[:MAX_OUTPUT_CHARS],
        "exit_code": proc.returncode,
        "timed_out": timed_out,
        "truncated": truncated
    }

def build_registry(scratch):
    scratch = Path(scratch)

    def run_python(code):
        return run_sandboxed(code, scratch)

    return {
        "run_python": {
            "fn": run_python,
            "description": ("Run a short Python 3 program in a sandbox and return its stdout, "
                            "stderr and exit code. No network, no other processes, files only in "
                            "the sandbox's own folder, at most 5 seconds."),
            "parameters": {
                "type": "object",
                "properties": {"code": {"type": "string", "description": "The Python source to run."}},
                "required": ["code"],
            },
            "permission": "execute",
        },
    }
