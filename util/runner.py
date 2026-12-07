"""Run the vendor's Windows programs (the fitters, the programming software) under wine.

Every job runs without a display. ``PRJBUREAU_RUNNER`` selects where:

* ``local`` (the default): in one wine prefix of its own, ``work/wine/local``. Needs only wine
  (and MinGW-w64 for the programs compiled from source).
* ``podman`` or ``docker``: in containers, through the engines' Python libraries (podman-py,
  docker-py), from a local image that is built when needed (``Containerfile.local``), on the
  image ``Containerfile`` describes (wine, MinGW-w64, Python; ``PRJBUREAU_IMAGE``, default
  ``prjbureau-wine``, built when missing or older than the runner): a prefix made by the image's
  own wine, the files of ``vendor/``, the compiled ``util/*.c``, and the job server
  (``util/jobserver.py``) and the script of a job that runs alone (``util/jobalone.sh``) are
  built into it, and it is built again when any of them changes. It stays on this machine: it holds the vendor files. Podman's API service is
  started (``podman system service``) when it is not running.

Jobs run side by side: a console program, such as a fitter, shares the environment with the
other jobs of its kind, each with a ``FITTERDIR`` of its own (``C:\\jobs\\ID``, links to the
vendor files) for the fitter's temporary files, and the job's directory as its working directory.
In the container modes they run in one long-lived container per checkout, which mounts ``work/``;
its job server, under the engine's init, listens on a socket in ``work/wine/``
(``multiprocessing.connection``), and every runner (a thread of a process) keeps a connection to
it, a worker of its own that runs its jobs one after another: the runners decide what runs where
(as Bazel's persistent workers), and a job costs no more than starting the program. The container ends ten
minutes after its last connection closed. A program that needs the environment to itself (a GUI
program, or one that uses the registry: ``kill``) runs alone: locally the other jobs wait for it,
and in the container modes it gets a throwaway container of its own; its job's directory is also
drive ``W:``, and every wine process is ended after it. A job whose directory is outside
``work/`` gets a throwaway container too.

The runner can itself run in a container, with the engine's socket mounted into it: it starts
the containers beside its own. They mount paths as the engine's host knows them: the checkout
mounted at the same path, or ``PRJBUREAU_HOST_ROOT`` naming it there.

A prefix holds, besides what ``wineboot`` makes, wine's ``null`` display driver (windows and
their messages work, nothing is drawn), the files of ``vendor/`` in ``C:\\vendor`` (the
``FITTERDIR`` of the programs that run alone), and the programs of ``util/*.c``, compiled.
"""

import os
import sys
import time
import fcntl
import shutil
import argparse
import tempfile
import uuid
import textwrap
import threading
import subprocess
from multiprocessing.connection import Client

from . import root_dir
from .vendor import vendor_dir


__all__ = ['RunnerError', 'run', 'mode', 'vendor_dir', 'SOURCES']


class RunnerError(Exception):
    pass


wine_dir = os.path.join(root_dir, 'work', 'wine')
mode = os.environ.get('PRJBUREAU_RUNNER', 'local')
image = os.environ.get('PRJBUREAU_IMAGE', 'prjbureau-wine')
if mode not in ('local', 'podman', 'docker'):
    raise RunnerError(f"PRJBUREAU_RUNNER is {mode!r}: local, podman or docker")

# no Mono/Gecko installers, no debugger dialogs, no debug output
WINE_ENV = {
    'WINEARCH': 'win32',
    'WINEDEBUG': '-all',
    'WINEDLLOVERRIDES': 'mscoree,mshtml=;winedbg.exe=d',
    'FITTERDIR': 'C:\\vendor',
}

# Programs compiled from source into every prefix: every util/NAME.c, compiled with MinGW-w64 into
# C:\NAME.exe (e.g. util.atmisp's driver).
SOURCES = {os.path.splitext(name)[0]: os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
           for name in sorted(os.listdir(os.path.dirname(os.path.abspath(__file__))))
           if name.endswith('.c')}


def _vendor_files():
    return sorted(name for name in os.listdir(vendor_dir)
                  if not name.startswith('.') and name != 'README.txt'
                  and os.path.isfile(os.path.join(vendor_dir, name)))


def _vendor_stamp():
    return ''.join(f"{name} {os.path.getsize(os.path.join(vendor_dir, name))} "
                   f"{os.path.getmtime(os.path.join(vendor_dir, name))}\n"
                   for name in _vendor_files())


def _stale_sources(prefix):
    return [(name, source) for name, source in SOURCES.items()
            if not os.path.exists(os.path.join(prefix, 'drive_c', name + '.exe'))
            or os.path.getmtime(os.path.join(prefix, 'drive_c', name + '.exe'))
               < os.path.getmtime(source)]


def _furnished(prefix):
    ready = os.path.join(prefix, '.vendor')
    return (os.path.exists(os.path.join(prefix, 'system.reg'))
            and os.path.exists(ready) and open(ready).read() == _vendor_stamp()
            and not _stale_sources(prefix))


def _furnish(prefix, compile_one):
    """Copy vendor/ into the prefix if it changed, and compile the sources that are newer than
    their programs."""
    ready = os.path.join(prefix, '.vendor')
    stamp = _vendor_stamp()
    if not (os.path.exists(ready) and open(ready).read() == stamp):
        target = os.path.join(prefix, 'drive_c', 'vendor')
        shutil.rmtree(target, ignore_errors=True)
        os.makedirs(target)
        for name in _vendor_files():
            shutil.copy(os.path.join(vendor_dir, name), target)
        with open(ready, 'w') as f:
            f.write(stamp)
    for name, source in _stale_sources(prefix):
        compile_one(source, name)
        if not os.path.exists(os.path.join(prefix, 'drive_c', name + '.exe')):
            raise RunnerError(f"could not compile {source}")


def _job_id():
    return uuid.uuid4().hex[:16]


def _report(args, status, error):
    """Print what wine said when a program that runs side by side failed (wine's messages are
    off: a failing program normally says nothing there, and wine's own failures do)."""
    if status not in (0, 124) and error.strip():
        print(f"util.runner: {args[0]} exited with status {status}; wine said:\n"
              f"{error.rstrip()}", file=sys.stderr, flush=True)


def _host_path(path):
    """`path` as the engine's host knows it, for a mount: the same, but under
    ``PRJBUREAU_HOST_ROOT`` when that names this checkout there (a runner in a container with
    the checkout mounted elsewhere)."""
    path = os.path.abspath(path)
    host_root = os.environ.get('PRJBUREAU_HOST_ROOT')
    if host_root and (path + os.sep).startswith(root_dir + os.sep):
        return os.path.normpath(os.path.join(host_root, os.path.relpath(path, root_dir)))
    return path


# --- local -----------------------------------------------------------------------------------------

def _local_env(prefix):
    env = {k: v for k, v in os.environ.items() if k not in ('DISPLAY', 'WAYLAND_DISPLAY')}
    env.update(WINE_ENV, WINEPREFIX=prefix)
    return env


def _quiet(args, env, timeout):
    return subprocess.run(args, env=env, timeout=timeout,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _make_local(prefix, env):
    if not os.path.exists(os.path.join(prefix, 'system.reg')):
        shutil.rmtree(prefix, ignore_errors=True)
        os.makedirs(prefix)
        _quiet(['wineboot', '-i'], env, 600)
        _quiet(['wine', 'reg', 'add', 'HKCU\\Software\\Wine\\Drivers',
                '/v', 'Graphics', '/d', 'null', '/f'], env, 120)
        _quiet(['wineserver', '-w'], env, 120)

    def compile_one(source, name):
        subprocess.run(['i686-w64-mingw32-gcc', '-O1', '-o',
                        os.path.join(prefix, 'drive_c', name + '.exe'), source, '-luser32'],
                       check=True)
    _furnish(prefix, compile_one)


def _run_local(args, job_dir, timeout, kill):
    prefix = os.path.join(wine_dir, 'local')
    os.makedirs(wine_dir, exist_ok=True)
    env = _local_env(prefix)
    with open(prefix + '.lock', 'w') as lock:
        # jobs that run side by side hold the lock shared; making or furnishing the prefix, and a
        # job that runs alone, hold it exclusively
        fcntl.flock(lock, fcntl.LOCK_EX if kill else fcntl.LOCK_SH)
        if not _furnished(prefix):
            fcntl.flock(lock, fcntl.LOCK_EX)
            _make_local(prefix, env)
            if not kill:
                fcntl.flock(lock, fcntl.LOCK_SH)

        status, stdout = 124, b''
        if kill:
            drive = os.path.join(prefix, 'dosdevices', 'w:')
            if os.path.lexists(drive):
                os.unlink(drive)
            os.symlink(os.path.abspath(job_dir), drive)
            try:
                result = subprocess.run(['timeout', str(timeout), 'wine'] + args, env=env,
                                        cwd=job_dir, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL)
                status, stdout = result.returncode, result.stdout
            finally:
                _quiet(['wineserver', '-k'], env, 60)
                _quiet(['wineserver', '-w'], env, 60)
            return status, stdout

        job_id = _job_id()
        fitter_dir = os.path.join(prefix, 'drive_c', 'jobs', job_id)
        os.makedirs(fitter_dir)
        try:
            for name in os.listdir(os.path.join(prefix, 'drive_c', 'vendor')):
                os.symlink(os.path.join(prefix, 'drive_c', 'vendor', name),
                           os.path.join(fitter_dir, name))
            for attempt in range(3):
                # stderr to a file, not a pipe: a wineserver the program starts keeps it open, and
                # a pipe would not end before the server does
                with tempfile.TemporaryFile() as stderr:
                    result = subprocess.run(['timeout', str(timeout), 'wine'] + args,
                                            env={**env, 'FITTERDIR': f"C:\\jobs\\{job_id}"},
                                            cwd=job_dir, stdout=subprocess.PIPE, stderr=stderr)
                    stderr.seek(0)
                    error = (stderr.read()[-4000:].decode(errors='replace')
                             if result.returncode else '')
                # a wineserver that ends (3 s after its last program) can lose a program that
                # starts as it goes: wine's client error, not the program's; again
                if 'wine client error' not in error:
                    break
            _report(args, result.returncode, error)
            return result.returncode, result.stdout
        finally:
            shutil.rmtree(fitter_dir, ignore_errors=True)


# --- containers --------------------------------------------------------------------------------------

_local = threading.local()
_base_lock = threading.Lock()


def _podman_url():
    runtime = os.environ.get('XDG_RUNTIME_DIR') or f"/run/user/{os.getuid()}"
    return os.environ.get('CONTAINER_HOST') or f"unix://{runtime}/podman/podman.sock"


def _client(refresh=False):
    """The engine's client, one per thread and process (a forked worker makes its own); `refresh`:
    a new one (a request failed: podman's service may have ended, and is started again)."""
    if refresh or getattr(_local, 'pid', None) != os.getpid():
        _local.client, _local.pid = None, os.getpid()
    if _local.client is None:
        if mode == 'podman':
            try:
                from podman import PodmanClient
            except ImportError:
                raise RunnerError("PRJBUREAU_RUNNER=podman needs podman-py: pip install podman")
            client = PodmanClient(base_url=_podman_url())
            if not _ping(client):
                _start_podman_service()
                client = PodmanClient(base_url=_podman_url())
        else:
            try:
                import docker
            except ImportError:
                raise RunnerError("PRJBUREAU_RUNNER=docker needs docker-py: pip install docker")
            client = docker.from_env()
        _local.client = client
    return _local.client


def _ping(client):
    try:
        return bool(client.ping())
    except Exception:
        return False


def _start_podman_service():
    # podman serves its API only while `podman system service` runs; it exits after 10 minutes
    # without a request. One process starts it, under a lock, if it is still not there: services
    # started side by side take the socket from each other, and none can be reached.
    from podman import PodmanClient
    url = _podman_url()
    if url.startswith('unix://'):
        os.makedirs(os.path.dirname(url[len('unix://'):]), exist_ok=True)
    # the lock is next to the socket: every checkout (and runner) that uses it takes the same one
    lock_path = (url[len('unix://'):] + '.lock' if url.startswith('unix://')
                 else os.path.join(wine_dir, 'podman-service.lock'))
    with open(lock_path, 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if _ping(PodmanClient(base_url=url)):
            return
        if shutil.which('podman') is None:
            # a runner in a container, say: the service is the host's to run
            raise RunnerError(f"podman's API service does not answer at {url}, and there is no "
                              f"podman here to start it (on the host: systemctl --user start "
                              f"podman.socket)")
        subprocess.Popen(['podman', 'system', 'service', '--time=600', url],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        for _ in range(100):
            if _ping(PodmanClient(base_url=url)):
                return
            time.sleep(0.1)
    raise RunnerError(f"podman's API service did not start at {url}")


def _missing(error):
    """Whether `error`, from looking up an image, says that it is not there (podman-py and
    docker-py raise ImageNotFound); any other error (the engine could not be asked) is not."""
    return any(c.__name__ in ('ImageNotFound', 'NotFound') for c in type(error).__mro__)


# What the runner needs of the image Containerfile describes: an image whose label
# prjbureau.runner differs from this (an older one) is built again.
IMAGE_VERSION = '2'


def _base_image(client):
    """The image Containerfile describes (wine, MinGW-w64, Python; no vendor file), built if
    missing or older than the runner."""
    try:
        found = client.images.get(image)
        labels = (found.attrs.get('Labels') or (found.attrs.get('Config') or {}).get('Labels')
                  or {})
        if labels.get('prjbureau.runner') == IMAGE_VERSION:
            return found
        print(f"the image {image} is older than the runner", file=sys.stderr)
    except Exception as error:
        if not _missing(error):
            raise
    print(f"building the image {image} from Containerfile", file=sys.stderr)
    # the context is Containerfile alone (a runner in a container sends it to the engine)
    with tempfile.TemporaryDirectory() as context:
        shutil.copy(os.path.join(root_dir, 'Containerfile'), context)
        # rm, forcerm: no intermediate containers left behind (docker-py keeps them otherwise)
        built = client.images.build(path=context, dockerfile='Containerfile', tag=image,
                                    rm=True, forcerm=True)
    return built[0] if isinstance(built, tuple) else built


# The files of the local image besides vendor/ and the sources: its Containerfile, and the job
# server and the script of a job that runs alone, which the containers run.
LOCAL_FILES = {
    'Containerfile': os.path.join(root_dir, 'Containerfile.local'),
    'jobs/jobserver.py': os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jobserver.py'),
    'jobs/jobalone.sh': os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jobalone.sh'),
}


def _local_image(client):
    """The local image to run the jobs in, built when it is missing or one of its inputs changed
    (the base image, the vendor files, the sources, the user)."""
    import hashlib
    os.makedirs(wine_dir, exist_ok=True)
    with _base_lock, open(os.path.join(wine_dir, mode + '-image.lock'), 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        base = _base_image(client)
        uid, gid = (0, 0) if mode == 'podman' else (os.getuid(), os.getgid())
        digest = hashlib.sha256(f"{base.id} {uid} {gid}\n".encode())
        for name, path in sorted(LOCAL_FILES.items()):
            digest.update(name.encode())
            digest.update(open(path, 'rb').read())
        for name in _vendor_files():
            digest.update(name.encode())
            digest.update(open(os.path.join(vendor_dir, name), 'rb').read())
        for name, source in sorted(SOURCES.items()):
            digest.update(name.encode())
            digest.update(open(source, 'rb').read())
        stamp = digest.hexdigest()[:16]
        tag = f"{image}-local:{stamp}"
        try:
            return client.images.get(tag)
        except Exception as error:
            if not _missing(error):
                raise
        print(f"building the local image {tag} (vendor/ and the prefix)", file=sys.stderr)
        with tempfile.TemporaryDirectory() as context:
            os.makedirs(os.path.join(context, 'vendor'))
            for name in _vendor_files():
                shutil.copy(os.path.join(vendor_dir, name), os.path.join(context, 'vendor'))
            os.makedirs(os.path.join(context, 'src'))
            for name, source in SOURCES.items():
                shutil.copy(source, os.path.join(context, 'src', name + '.c'))
            for name, path in LOCAL_FILES.items():
                os.makedirs(os.path.dirname(os.path.join(context, name)), exist_ok=True)
                shutil.copy(path, os.path.join(context, name))
            built = client.images.build(path=context, dockerfile='Containerfile', tag=tag,
                                        rm=True, forcerm=True,
                                        buildargs={'BASE': base.id, 'UID': str(uid),
                                                   'GID': str(gid), 'STAMP': stamp})
        built = built[0] if isinstance(built, tuple) else built
        # the local images of earlier inputs are of no more use, unless a container (of another
        # checkout, say) still runs from one: those stay (no force, which would remove the
        # containers too) until a later build
        for old in client.images.list():
            if old.id != built.id and any(t.split('/')[-1].startswith(f"{image}-local:")
                                          for t in old.tags):
                try:
                    client.images.remove(old.id)
                except Exception:
                    pass
        return built


def _bind(source, target):
    """The arguments of `create` that mount `source`, a path as the engine's host knows it, at
    `target`: a bind mount, which refuses a missing source (docker makes a missing source of a
    volume, as root, on its host; podman-py 4 takes a path in `volumes` for a volume's name)."""
    if mode == 'docker':
        import docker.types
        return dict(mounts=[docker.types.Mount(target, source, type='bind')])
    return dict(mounts=[{'type': 'bind', 'source': source, 'target': target}])


_MOUNTS = ("a runner in a container needs this checkout mounted at the same path as on the "
           "engine's host, or PRJBUREAU_HOST_ROOT naming it there")


def _not_shared(job_dir):
    return RunnerError(f"the container does not see {job_dir} (mounted from "
                       f"{_host_path(job_dir)}): {_MOUNTS}")


def _run_in_container(args, job_dir, timeout):
    client = _client()
    local = _local_image(client)
    options = dict(network_mode='none') if mode == 'podman' else dict(network_disabled=True)
    marker = f".runner-{_job_id()}"
    open(os.path.join(job_dir, marker), 'w').close()
    container = client.containers.create(
        local.id, ['bash', '/opt/prjbureau/jobalone.sh', str(timeout), marker] + args,
        init=True, **_bind(_host_path(job_dir), '/job'), **options)
    try:
        container.start()
        status = container.wait()
        if isinstance(status, dict):
            status = status.get('StatusCode', 1)
        if status == 199 and os.path.exists(os.path.join(job_dir, marker)):
            raise _not_shared(job_dir)
        stdout = container.logs(stdout=True, stderr=False)
        if not isinstance(stdout, bytes):
            stdout = b''.join(stdout)
        return status, stdout
    finally:
        try:
            container.remove(force=True)
        except Exception:
            pass    # already gone
        if os.path.exists(os.path.join(job_dir, marker)):
            os.unlink(os.path.join(job_dir, marker))


# Jobs that run side by side share one long-lived container per checkout and local image, which
# mounts work/ as /work. Its job server (util/jobserver.py, under the engine's init) listens on a
# Unix socket in work/wine/, which the runners reach through the mount, through
# multiprocessing.connection: every runner (a thread of a process) keeps a connection, a worker of
# its own that runs its jobs one after another, so the runners decide what runs where. It ends
# IDLE seconds after its last connection closed.
IDLE = 600
work_root = os.path.join(root_dir, 'work')

_workers = threading.local()


def _connect(path):
    # a Unix socket's path has room for about 100 bytes: reach the socket through its directory
    directory = os.open(os.path.dirname(path), os.O_PATH)
    try:
        return Client(f"/proc/self/fd/{directory}/{os.path.basename(path)}", family='AF_UNIX')
    finally:
        os.close(directory)


def _start_shared(client, local, name, path):
    """Start the shared container `name`, unless it runs (or another runner started it)."""
    error = None
    os.makedirs(wine_dir, exist_ok=True)
    # the runners of this checkout, prefetch's workers among them, look for the same container
    with open(os.path.join(wine_dir, mode + '-jobs.lock'), 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            _connect(path).close()
            return
        except OSError:
            pass
        for _ in range(100):
            try:
                container = client.containers.get(name)
                container.reload()
                if container.status == 'running':
                    return                  # starting: its server is not listening yet
                container.remove(force=True)
            except Exception:
                pass                        # none, or it is being removed
            try:
                options = (dict(network_mode='none') if mode == 'podman'
                           else dict(network_disabled=True))
                container = client.containers.create(
                    local.id, ['python3', '/opt/prjbureau/jobserver.py',
                               f"/work/wine/{name}.sock", str(IDLE)],
                    name=name, auto_remove=True, init=True,
                    **_bind(_host_path(work_root), '/work'), **options)
                container.start()
                return
            except Exception as exn:
                error = exn
                time.sleep(0.1)             # the name is still taken by one that ended
        raise RunnerError(f"could not start the container {name}, which mounts "
                          f"{_host_path(work_root)} ({error}); {_MOUNTS}")


def _worker(fresh):
    """This thread's connection to a worker in the shared container (a forked process makes its
    own); `fresh`: a new one, after a failure (the container, or podman's service, may have
    ended)."""
    state = _workers
    if fresh or getattr(state, 'pid', None) != os.getpid():
        if getattr(state, 'pid', None) == os.getpid() and state.conn is not None:
            state.conn.close()
        state.conn, state.pid = None, os.getpid()
    if state.conn is None:
        import hashlib
        client = _client(refresh=fresh)
        local = _local_image(client)
        # the user the containers run as (rootless podman's root is the caller, outside a
        # container or in one), the checkout as the engine's host knows it, the local image
        # (which holds the job server)
        uid = 0 if mode == 'podman' else os.getuid()
        name = (f"{image}-jobs-{uid}-"
                f"{hashlib.sha256(_host_path(work_root).encode()).hexdigest()[:8]}-"
                f"{local.id.split(':')[-1][:12]}")
        path = os.path.join(wine_dir, name + '.sock')
        try:
            conn = _connect(path)
        except OSError:
            _start_shared(client, local, name, path)
            for _ in range(600):
                try:
                    conn = _connect(path)
                    break
                except OSError:
                    time.sleep(0.1)
            else:
                raise _not_shared(work_root)
        state.conn = conn
    return state


def _run_side_by_side(args, job_dir, timeout):
    inside = '/work/' + os.path.relpath(os.path.abspath(job_dir), os.path.abspath(work_root))
    request = {'args': args, 'dir': inside, 'timeout': timeout}
    error = None
    for attempt in range(5):
        # a request whose answer did not come is sent again: these jobs (console programs that
        # write to their directory) can run twice
        try:
            worker = _worker(fresh=attempt > 0)
            worker.conn.send(request)
            if not worker.conn.poll(timeout + 120):
                raise TimeoutError("the worker did not answer")
            answer = worker.conn.recv()
            _report(args, answer['status'], answer['error'])
            return answer['status'], answer['stdout']
        except RunnerError:
            raise
        except Exception as exn:
            error = exn
            time.sleep(min(attempt, 2))
    raise RunnerError(f"the shared container could not run a job: {error!r}")


# --- the interface -------------------------------------------------------------------------------------

def run(args, job_dir, *, timeout=300, kill=False):
    """Run the Windows program ``args[0]`` (a path such as ``C:\\vendor\\fit1502.exe``, or a name,
    taken from ``C:\\vendor``) with ``args[1:]`` in ``job_dir``, its working directory. A console
    program (the fitters) runs side by side with the other jobs, with a ``FITTERDIR`` of its own;
    ``run`` may be called from several threads and processes at once. ``kill``: the program needs
    the environment to itself (a GUI program, or one that uses the registry): it runs alone, with
    ``job_dir`` also as drive ``W:``, and every wine process of the environment is ended
    afterwards. A program that outlives ``timeout`` seconds is ended, with status 124. Returns
    ``(status, stdout)``."""
    args = list(args)
    if '\\' not in args[0]:
        args[0] = 'C:\\vendor\\' + args[0]
    if not kill and any(arg[:2].upper() == 'W:' for arg in args):
        raise RunnerError("drive W: is there only for a program that runs alone (kill=True)")
    if mode == 'local':
        return _run_local(args, job_dir, timeout, kill)
    if kill or os.path.relpath(os.path.abspath(job_dir),
                               os.path.abspath(work_root)).startswith('..'):
        return _run_in_container(args, job_dir, timeout)
    return _run_side_by_side(args, job_dir, timeout)


def arg_parser():
    parser = argparse.ArgumentParser(description=textwrap.dedent("""
    Run a vendor console program under wine without a display, in the current directory.
    PROGRAM is a file name in C:\\vendor (a copy of vendor/) or a Windows path. PRJBUREAU_RUNNER
    selects where: local (one wine prefix of its own; the default), podman or docker (a
    container that jobs share, for a directory under work/; a throwaway container otherwise).
    Jobs run side by side.
    """))
    parser.add_argument(
        '--timeout', metavar='SECONDS', type=int, default=300,
        help='end the program after SECONDS (default: %(default)s)')
    parser.add_argument(
        'program', metavar='PROGRAM', type=str,
        help='e.g. fit1502.exe')
    parser.add_argument(
        'args', metavar='ARG', type=str, nargs=argparse.REMAINDER,
        help='its arguments')
    return parser


def main():
    args = arg_parser().parse_args()
    status, stdout = run([args.program] + args.args, os.getcwd(), timeout=args.timeout)
    sys.stdout.buffer.write(stdout)
    sys.exit(status)


if __name__ == '__main__':
    main()
