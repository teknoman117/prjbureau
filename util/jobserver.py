"""The job server of util.runner's shared container (PRJBUREAU_RUNNER=podman or docker).

It runs in the container (``python3 /opt/prjbureau/jobserver.py SOCKET IDLE``), with Python's
standard library only, under the engine's init (which reaps wine's orphans and passes signals on).
It listens on SOCKET, a Unix socket in the mounted ``work/`` (``work/wine/``), through
``multiprocessing.connection``. Every connection is a worker of one runner (a thread of a process
on the host, or in a container beside this one): it runs that runner's jobs one after another, so
the runners decide what runs where; the server has no queue. A request is a dict (``args``,
``dir``, ``timeout``); the answer a dict (``status``, ``stdout``, and ``error``: what wine said, if
the program failed). Each job gets a ``FITTERDIR`` of its own, ``C:\\jobs\\ID`` (links to the vendor
files: the fitters write temporary files with fixed names there). The container's wineserver runs
as long as the server, persistent: a wineserver that ends when its last program has ended (after
3 s) can lose a program that starts as it goes ("wine client error: recvmsg: Connection reset by
peer", status 1); a job that fails with a wine client error all the same is run again. Should the
wineserver end, the server ends with it, and the container: what wine left is not to be trusted,
and the runners send their jobs again to a container started afresh. The server also ends IDLE
seconds after its last connection closed, and on SIGTERM.
"""

import os
import sys
import time
import uuid
import shutil
import signal
import tempfile
import threading
import subprocess
from multiprocessing.connection import Listener


prefix = os.environ['WINEPREFIX']
vendor = os.path.join(prefix, 'drive_c', 'vendor')
jobs = os.path.join(prefix, 'drive_c', 'jobs')
wineserver = None                           # the container's wineserver, started by main()


def run(request, end):
    for attempt in range(3):
        answer = run_once(request)
        if wineserver.poll() is not None:
            end()                           # the job may have lost its wineserver: no answer
        if 'wine client error' not in answer['error']:
            break
    return answer


def run_once(request):
    job_id = uuid.uuid4().hex[:16]
    fitter_dir = os.path.join(jobs, job_id)
    os.makedirs(fitter_dir)
    try:
        for name in os.listdir(vendor):
            os.symlink(os.path.join(vendor, name), os.path.join(fitter_dir, name))
        # stderr to a file, not a pipe: a wineserver the program starts keeps it open, and a pipe
        # would not end before the server does
        with tempfile.TemporaryFile() as stderr:
            result = subprocess.run(['timeout', str(request['timeout']), 'wine', *request['args']],
                                    cwd=request['dir'], stdout=subprocess.PIPE, stderr=stderr,
                                    env={**os.environ, 'FITTERDIR': 'C:\\jobs\\' + job_id})
            stderr.seek(0)
            error = stderr.read()[-4000:] if result.returncode else b''
        return {'status': result.returncode, 'stdout': result.stdout,
                'error': error.decode(errors='replace')}
    except OSError as exn:
        return {'status': 125, 'stdout': b'', 'error': str(exn)}
    finally:
        shutil.rmtree(fitter_dir, ignore_errors=True)


def main():
    path, idle = sys.argv[1], int(sys.argv[2])
    os.makedirs(jobs, exist_ok=True)

    def end(*_):
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        wineserver.terminate()
        os._exit(0)

    global wineserver
    wineserver = subprocess.Popen(['wineserver', '-f', '-p'],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def guard():
        wineserver.wait()
        end()

    threading.Thread(target=guard, daemon=True).start()

    signal.signal(signal.SIGTERM, end)
    try:
        os.unlink(path)                     # left by a container that was killed
    except FileNotFoundError:
        pass
    listener = Listener(path, family='AF_UNIX', backlog=128)
    lock = threading.Lock()
    state = {'workers': 0, 'last': time.time()}

    def serve(conn):
        try:
            while True:
                try:
                    request = conn.recv()
                except EOFError:
                    break                   # the runner closed its connection
                conn.send(run(request, end))
        except OSError:
            pass                            # the runner went away
        finally:
            conn.close()
            with lock:
                state['workers'] -= 1
                state['last'] = time.time()

    def watch():
        while True:
            time.sleep(5)
            with lock:
                if state['workers'] == 0 and time.time() - state['last'] >= idle:
                    end()

    threading.Thread(target=watch, daemon=True).start()
    while True:
        conn = listener.accept()
        with lock:
            state['workers'] += 1
            state['last'] = time.time()
        threading.Thread(target=serve, args=(conn,), daemon=True).start()


if __name__ == '__main__':
    main()
