"""User-only subprocess boundary. No shell evaluation; injectable for tests."""
import os
import signal
import subprocess
from dataclasses import dataclass

@dataclass
class Result:
    returncode: int
    stdout: str = ''
    stderr: str = ''

class CommandError(RuntimeError):
    def __init__(self, message, code=2):
        super().__init__(message)
        self.code = code if code > 0 else 128 - code

class Runner:
    def __init__(self, log=None):
        self.log = log
        self.lock_fd = None

    def run(self, args, *, env=None, capture=True, timeout=60, secret=False):
        if capture:
            p = subprocess.run(args, env=env, text=True, capture_output=True, timeout=timeout, close_fds=True)
            if self.log and not secret:
                self.log.write(p.stdout + p.stderr); self.log.flush()
            return Result(p.returncode, p.stdout, p.stderr)
        # Stream large Borg logs instead of buffering a complete backup in RAM.
        p = subprocess.Popen(args, env=env, text=True, stdout=self.log, stderr=subprocess.STDOUT, close_fds=True,
                             pass_fds=(() if self.lock_fd is None else (self.lock_fd,)))
        try:
            return Result(p.wait(timeout=timeout))
        except BaseException:
            p.terminate()
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill(); p.wait()
            raise

    def digest_stdout(self, args, *, env, limit, timeout=3600):
        """Bounded streaming extract verification with deadline and child reaping."""
        import hashlib
        import selectors
        import time
        p = subprocess.Popen(args, env=env, stdout=subprocess.PIPE, stderr=self.log,
                             close_fds=True, pass_fds=(() if self.lock_fd is None else (self.lock_fd,)))
        digest, total = hashlib.sha256(), 0
        selector = selectors.DefaultSelector()
        selector.register(p.stdout, selectors.EVENT_READ)
        deadline = time.monotonic() + timeout
        try:
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0: raise CommandError('Extract verification timed out')
                for key, _ in selector.select(min(remaining, 1)):
                    chunk = os.read(key.fileobj.fileno(), 65536)
                    if not chunk:
                        selector.unregister(key.fileobj); continue
                    total += len(chunk)
                    if total > limit: raise CommandError('Extract exceeds expected size')
                    digest.update(chunk)
            if p.wait(timeout=max(0.01, deadline-time.monotonic())) != 0:
                raise CommandError('Extract verification failed')
            return digest.hexdigest(), total
        finally:
            selector.close(); p.stdout.close()
            if p.poll() is None:
                p.kill(); p.wait()

    def capture_stdout(self, args, *, env, limit=65536, timeout=60):
        """Bound metadata output and reap the child on all failure paths."""
        import selectors
        import time
        p = subprocess.Popen(args, env=env, stdout=subprocess.PIPE, stderr=self.log,
                             close_fds=True, pass_fds=(() if self.lock_fd is None else (self.lock_fd,)))
        output=bytearray(); selector=selectors.DefaultSelector()
        selector.register(p.stdout,selectors.EVENT_READ); deadline=time.monotonic()+timeout
        try:
            while selector.get_map():
                remaining=deadline-time.monotonic()
                if remaining<=0:raise CommandError('Metadata request timed out')
                for key,_ in selector.select(min(remaining,1)):
                    data=os.read(key.fileobj.fileno(),65536)
                    if not data:selector.unregister(key.fileobj);continue
                    output.extend(data)
                    if len(output)>limit:raise CommandError('Metadata output exceeds limit')
            if p.wait(timeout=max(0.01,deadline-time.monotonic()))!=0:raise CommandError('Metadata request failed')
            return bytes(output).decode('utf-8')
        finally:
            selector.close();p.stdout.close()
            if p.poll() is None:p.kill();p.wait()

    def start_sleep_guard(self):
        return subprocess.Popen(['/usr/bin/caffeinate', '-i', '-s', '-w', str(os.getpid())], close_fds=True)

def checked(result, message):
    if result.returncode:
        raise CommandError(message, result.returncode)
    return result

def environment():
    # No inherited Borg overrides, passphrase FDs, shell hooks or DYLD injection.
    return {k: v for k, v in os.environ.items() if not k.startswith(('BORG_', 'DYLD_', 'PYTHON')) and k not in ('BASH_ENV', 'ENV', 'CDPATH', 'SHELLOPTS', 'BASHOPTS')} | {
        'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'LC_ALL': 'C', 'BORG_EXIT_CODES': 'legacy'}
