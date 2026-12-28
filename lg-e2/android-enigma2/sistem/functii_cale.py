# -*- coding: utf-8 -*-
"""E2A2412A: which functions of the C library, asked for by the programs and libraries of the package, take a path or are killed by Android's filter and are
NOT in radacina.so (and which programs radacina.so can not help at all: static ones, or packed with UPX).
  py -3.12 -I functii_cale.py sistem.tar"""
import collections
import re
import struct
import sys
import tarfile

CALE = set("""open open64 openat openat64 __open_2 __open64_2 __openat_2 __openat64_2 creat creat64 fopen fopen64 freopen freopen64 opendir stat stat64 lstat lstat64
__stat64_time64 __lstat64_time64 fstatat fstatat64 __fstatat64_time64 __xstat __xstat64 __lxstat __lxstat64 __fxstatat __fxstatat64 statx statfs statfs64 statvfs statvfs64 access faccessat
euidaccess eaccess mkdir mkdirat unlink unlinkat rmdir remove chdir chmod lchmod fchmodat chown lchown fchownat truncate truncate64 rename renameat renameat2 link linkat symlink symlinkat
readlink readlinkat __readlink_chk __readlinkat_chk realpath __realpath_chk canonicalize_file_name getcwd __getcwd_chk get_current_dir_name getwd utime utimes __utime64 __utimes64 __lutimes64 lutimes
utimensat __utimensat64 futimesat __futimesat64 mknod mknodat __xmknod __xmknodat mkfifo mkfifoat pathconf inotify_add_watch getxattr lgetxattr listxattr llistxattr setxattr lsetxattr removexattr
lremovexattr mkstemp mkstemp64 mkostemp mkostemp64 mkstemps mkstemps64 mkostemps mkostemps64 mkdtemp mktemp tempnam tmpnam tmpfile tmpfile64 dlopen dlmopen shm_open shm_unlink bind connect
execve execv execvp execvpe execl execlp execle posix_spawn posix_spawnp system popen pclose scandir scandir64 scandirat nftw nftw64 ftw ftw64 __nftw64_time64 __ftw64_time64 glob glob64 __glob64_time64 fts_open
fts64_open __fts64_open_time64 mount umount umount2 swapon swapoff chroot pivot_root acct setmntent getmntent ftok sem_open sem_unlink bindtextdomain wordexp name_to_handle_at fexecve execveat
getpwnam getpwuid getpwnam_r getpwuid_r getgrnam getgrgid getgrnam_r getgrgid_r getspnam getgrouplist initgroups getservbyname gethostbyname setlocale newlocale iconv_open tzset sethostname
setuid seteuid setreuid setresuid setgid setegid setregid setresgid setgroups getpgrp pause syscall shmget shmat shmdt shmctl semget semop semctl semtimedop msgget settimeofday clock_settime
__clock_settime64 __settimeofday64 adjtimex reboot sendmsg sendto login_tty openpty forkpty posix_openpt ptsname getuid geteuid""".split())


def nedefinite(d):
	"""(undefined names, defined names, kind) of a 32 bit little endian ELF file"""
	shoff, = struct.unpack_from("<I", d, 32)
	shent, shn, _ = struct.unpack_from("<HHH", d, 46)
	phoff, = struct.unpack_from("<I", d, 28)
	phn, = struct.unpack_from("<H", d, 44)
	fel = [struct.unpack_from("<I", d, phoff + 32 * i)[0] for i in range(phn)]
	n, df = set(), set()
	for i in range(shn):
		s = struct.unpack_from("<10I", d, shoff + shent * i)
		if s[1] != 11:
			continue
		t = struct.unpack_from("<10I", d, shoff + shent * s[6])
		for k in range(1, s[5] // 16):
			nm, _v, _z, _i, _o, sec = struct.unpack_from("<IIIBBH", d, s[4] + 16 * k)
			e = d.index(b"\0", t[4] + nm)
			(df if sec else n).add(d[t[4] + nm:e].decode("ascii", "replace"))
	return n, df, "static" if 2 not in fel else "UPX" if not n and b"UPX!" in d[:4096] else ""


cere, statice, are = collections.defaultdict(list), [], set()
with tarfile.open(sys.argv[1]) as a:
	for m in a:
		if not m.isreg() or m.size < 100:
			continue
		f = a.extractfile(m)
		if f.read(4) != b"\x7fELF":
			continue
		d = b"\x7fELF" + f.read()
		n, df, fel = nedefinite(d)
		if m.name.endswith(("radacina.so", "ecran.so")):
			are |= df
			continue
		if fel or b"UPX!" in d[:512]:
			statice.append("%s (%s)" % (m.name, "UPX" if b"UPX!" in d[:512] else fel))
			continue
		if m.name in ("lib/libc.so.6", "lib/ld-linux-armhf.so.3"):
			continue
		for x in n & CALE:
			cere[x].append(m.name)
print("not covered:")
for x, v in sorted(cere.items(), key=lambda t: -len(t[1])):
	if x not in are:
		print("  %-24s %4d  %s" % (x, len(v), ", ".join(re.sub(r"^usr/", "", y) for y in sorted(v, key=lambda y: "enigma2" not in y)[:6])))
print("\nstatic or packed, %d: %s" % (len(statice), ", ".join(statice)))
