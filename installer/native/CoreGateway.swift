// Privileged executable: fixed target, strict protocol, completely fresh environment.
import Darwin

func die(_ text: String, _ code: Int32) -> Never {
    text.withCString { _ = write(STDERR_FILENO, $0, strlen($0)) }
    exit(code)
}
let args = CommandLine.arguments
let actions = ["backup", "dry-run", "probe", "wake-enable", "wake-disable"]
func hex(_ s: String, count: Int) -> Bool {
    s.utf8.count == count && s.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
}
guard args.count == 5, actions.contains(args[1]), hex(args[2], count: 32),
      let pid = Int32(args[3]), pid > 0, hex(args[4], count: 64) else { die("Invalid Merlin core helper protocol\n", 64) }
guard geteuid() == 0 else { die("Merlin core gateway requires sudo authorization\n", 77) }
guard let value = getenv("SUDO_UID"), let uid = UInt32(String(cString: value)), uid > 0 else { die("Configured sudo user required\n", 77) }
let script = "/Library/Application Support/MacBorgBackup/engine/merlin/core.sh"
let command = ["/bin/bash", script] + Array(args.dropFirst())
let environment = ["PATH=/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL=C", "SUDO_UID=\(uid)"]
var argv = command.map { strdup($0) } + [nil]
var envp = environment.map { strdup($0) } + [nil]
execve("/bin/bash", &argv, &envp)
die("Cannot execute protected Merlin core helper\n", 71)
