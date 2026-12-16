"""Task-private URO-05 artifact audit. This is not a provider-visible tool."""
import gzip
import hashlib
import os
import stat

N = 1 << 20
NAMES = frozenset(("routes.json", "measurements.json.gz"))

class Reader:
    def __init__(self, stream):
        self.stream = stream
        self.digest = hashlib.sha256()
        self.length = 0

    def read(self, n):
        if not 0 <= n <= N:
            raise ValueError("unbounded audit read")
        b = self.stream.read(n)
        self.digest.update(b)
        self.length += len(b)
        return b

def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)

def digest_path(path, compressed):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("expected regular task artifact")
        reader = Reader(stream)
        if compressed:
            plain = hashlib.sha256()
            plain_n = 0
            with gzip.GzipFile(fileobj=reader, mode="rb") as unz:
                while b := unz.read(N):
                    plain.update(b)
                    plain_n += len(b)
            result = plain.hexdigest()
        else:
            while reader.read(N):
                pass
            plain_n = reader.length
            result = reader.digest.hexdigest()
        if (reader.length != info.st_size or
                _identity(info) != _identity(os.fstat(stream.fileno())) or
                _identity(info) != _identity(path.lstat())):
            raise ValueError("artifact changed during digest")
        return dict(length=reader.length, sha256=reader.digest.hexdigest()), result, plain_n

def scoped_digest(cp, call_id, name):
    # Same host grant, source check, bound operation and verb restrictions as
    # pinned Checkpoint.artifact, plus no symlink and immutable-file checks.
    from checkpoint import require, source_digest
    require(cp.active and cp.measures is not None and cp._valid(cp.grant)
            and source_digest(cp.path) == cp.grant["source"], "not authorized")
    folder, req = cp.measures.artifacts[call_id]
    require(req["algorithm"] == "relations" and name in NAMES and cp._valid(req),
            "unknown or denied artifact")
    receipt = digest_path(folder / name, name.endswith(".gz"))
    require(cp._valid(req) and cp._valid(cp.grant), "revoked")
    return receipt
