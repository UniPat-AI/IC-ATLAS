import os,stat
class Infra(RuntimeError):pass
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


class Infra(Exception):
    pass


def is_root():
    return os.geteuid() == 0


def open_dir(path, create=False):
    """Open an absolute directory path one component at a time without following links."""
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in [p for p in os.path.abspath(path).split("/") if p]:
            try:
                nfd = os.open(part, DIR_FLAGS, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                os.mkdir(part, 0o755, dir_fd=fd)
                nfd = os.open(part, DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = nfd
        return fd
    except BaseException:
        os.close(fd)
        raise


class LogGuard:
    """Make the report directory and its ancestors unwritable for simulation users."""

    def __init__(self, out):
        self.report_dir = os.path.dirname(os.path.abspath(out))
        self.changed = []

    def engage(self):
        parts = [p for p in self.report_dir.split("/") if p]
        fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        path = ""
        try:
            for idx, part in enumerate(parts):
                path += "/" + part
                try:
                    nfd = os.open(part, DIR_FLAGS, dir_fd=fd)
                except FileNotFoundError:
                    os.mkdir(part, 0o755, dir_fd=fd)
                    nfd = os.open(part, DIR_FLAGS, dir_fd=fd)
                os.close(fd)
                fd = nfd
                st = os.fstat(fd)
                mode = stat.S_IMODE(st.st_mode)
                if idx == len(parts) - 1:
                    if is_root() and st.st_uid != 0:
                        raise Infra(f"report directory {path} is not owned by root")
                    if mode != 0o755:
                        os.fchmod(fd, 0o755)
                elif mode & 0o022 and (is_root() or st.st_uid == os.geteuid()):
                    os.fchmod(fd, mode & ~0o022)
                    self.changed.append((path, mode, st.st_dev, st.st_ino))
        finally:
            os.close(fd)

    def restore(self):
        while self.changed:
            path, mode, dev, ino = self.changed.pop()
            fd = open_dir(path)
            try:
                st = os.fstat(fd)
                if (st.st_dev, st.st_ino) == (dev, ino):
                    os.fchmod(fd, mode)
            finally:
                os.close(fd)


