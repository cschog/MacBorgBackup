// Root-only activation serializer. Never granted via sudoers to the backup user.
import Darwin

func fail(_ message: String) -> Never {
    message.withCString { _ = write(STDERR_FILENO, $0, strlen($0)) }
    exit(2)
}
func trusted(_ name: String) -> Bool {
    var path = name
    while path != "/" {
        var info = stat()
        guard lstat(path, &info) == 0, info.st_uid == 0, info.st_mode & 0o022 == 0,
              info.st_mode & S_IFMT != S_IFLNK else { return false }
        guard let slash = path.lastIndex(of: "/") else { return false }
        path = slash == path.startIndex ? "/" : String(path[..<slash])
    }
    return true
}
let args = CommandLine.arguments
guard geteuid() == 0, args.count >= 4, let uid = UInt32(args[2]), uid > 0,
      args[1].hasPrefix("/"), trusted(args[3]) else { fail("Invalid maintenance invocation\n") }
let fd = open(args[1], O_RDONLY | O_NOFOLLOW | O_NONBLOCK)
if fd >= 0 {
    var info = stat()
    guard fstat(fd, &info) == 0, info.st_uid == uid, info.st_mode & S_IFMT == S_IFREG,
          flock(fd, LOCK_EX | LOCK_NB) == 0 else { fail("Engine is active or lock is unsafe\n") }
    // Descriptor deliberately survives exec; root shell and all its children retain it.
    _ = fcntl(fd, F_SETFD, 0)
} else if errno != ENOENT { fail("Cannot inspect engine lock\n") }
let command = ["/bin/bash", args[3], "--locked"] + Array(args.dropFirst(4))
let environment = ["PATH=/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL=C", "MACBORG_MAINTENANCE_LOCK=1"]
var argv = command.map { strdup($0) } + [nil]
var envp = environment.map { strdup($0) } + [nil]
execve("/bin/bash", &argv, &envp)
fail("Cannot execute protected activation script\n")
