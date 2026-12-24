/* HD Satelit Windows: antet inclus fortat (-include) in toata compilarea. Straturile de
 * compatibilitate POSIX/Linux peste Win32. Scris de noi. */
#ifndef HDSWIN_H
#define HDSWIN_H
#ifdef _WIN32
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#define WIN32_LEAN_AND_MEAN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <io.h>
#include <fcntl.h>
#include <direct.h>
#include <stdint.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <process.h>
#include <malloc.h>
#include <stdio.h>
#include <linux/types.h>
#ifndef LITTLE_ENDIAN
#define LITTLE_ENDIAN 1234
#define BIG_ENDIAN 4321
#define BYTE_ORDER LITTLE_ENDIAN
#endif
#define __LITTLE_ENDIAN 1234
#define __BIG_ENDIAN 4321
#define __BYTE_ORDER 1234
#include <stdlib.h>
#define be64toh(x) _byteswap_uint64(x)
#define htobe64(x) _byteswap_uint64(x)
#define be32toh(x) _byteswap_ulong(x)
#define htobe32(x) _byteswap_ulong(x)
#define be16toh(x) _byteswap_ushort(x)
#define htobe16(x) _byteswap_ushort(x)
#define le16toh(x) (x)
#define le32toh(x) (x)
#define le64toh(x) (x)
#define htole16(x) (x)
#define htole32(x) (x)
#define htole64(x) (x)
#ifdef __cplusplus
#include <cstdio>
#include <cstdlib>
#include <string>
#endif
#ifndef O_CLOEXEC
#define O_CLOEXEC 0
#endif
#ifndef O_NONBLOCK
#define O_NONBLOCK 0x4000
#endif
#ifndef O_LARGEFILE
#define O_LARGEFILE 0
#endif
#ifndef O_SYNC
#define O_SYNC 0
#endif
#ifndef O_NOCTTY
#define O_NOCTTY 0
#endif
#ifndef O_DIRECT
#define O_DIRECT 0
#endif
#define F_GETFL 3
#define F_SETFL 4
#define F_GETFD 1
#define F_SETFD 2
/* PCP1312A: Components hdsfluxhttp (0.8.1) dubleaza socketul pentru diagnostic; pe Windows nu se dubleaza (fcntl intoarce -1) */
#ifndef F_DUPFD_CLOEXEC
#define F_DUPFD_CLOEXEC 1030
#endif
#define FD_CLOEXEC 1
#define fdatasync hds_fsync
#define fsync hds_fsync
#define lstat stat
#ifndef S_ISLNK
#define S_ISLNK(m) 0
#endif
#ifndef S_IFLNK
#define S_IFLNK 0
#endif
#ifndef S_ISSOCK
#define S_ISSOCK(m) 0
#endif
#ifndef S_IRGRP
#define S_IRGRP 0
#endif
#ifndef S_IWGRP
#define S_IWGRP 0
#endif
#ifndef S_IROTH
#define S_IROTH 0
#endif
#ifndef S_IWOTH
#define S_IWOTH 0
#endif
#ifndef S_IXUSR
#define S_IXUSR 0
#endif
#ifndef S_IXGRP
#define S_IXGRP 0
#endif
#ifndef S_IXOTH
#define S_IXOTH 0
#endif
#ifndef S_IRWXU
#define S_IRWXU 0
#endif
#ifndef SIGUSR1
#define SIGUSR1 10
#endif
#ifndef SIGUSR2
#define SIGUSR2 12
#endif
#ifndef SIGPIPE
#define SIGPIPE 13
#endif
#ifndef SIGALRM
#define SIGALRM 14
#endif
#ifndef SIGKILL
#define SIGKILL 9
#endif
#ifndef SIGHUP
#define SIGHUP 1
#endif
#ifndef SIGQUIT
#define SIGQUIT 3
#endif
#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0
#endif
#define SOCK_CLOEXEC 0
#define SOCK_NONBLOCK 0
#define SUN_LEN(p) sizeof(*(p))
#define WRDE_NOCMD 7
#define SI_USER 0
#define SI_QUEUE -1
#define SI_TKILL -6
#define SA_SIGINFO 4
#define SIGBUS 7
#define ECHO 8
#define ICANON 2
#define ECHOK 32
#define ECHOE 16
#define ECHONL 64
#define EFD_CLOEXEC 0
#define EFD_NONBLOCK 0
#define KDSETMODE 0x4B3A
#define KD_TEXT 0
#define KD_GRAPHICS 1
#define major(x) ((x)>>8)
#define minor(x) ((x)&0xff)
#define strcasestr hds_strcasestr
#define timegm _mkgmtime
#define getpgrp() 0
typedef unsigned long sigset_t_hds;
#define sigset_t sigset_t_hds
#define sigfillset(s) (*(s)=~0UL,0)
typedef struct { void *x[4]; } hds_gregs;
#define IN_ATTRIB 4
#define popen _popen
#define pclose _pclose
#define setsockopt(s,l,o,v,n) setsockopt((SOCKET)(s),l,o,(const char*)(v),n)
#define getsockopt(s,l,o,v,n) getsockopt((SOCKET)(s),l,o,(char*)(v),n)
#ifdef __cplusplus
extern "C" {
#endif
ssize_t getline(char **lp, size_t *n, FILE *f);
#ifdef __cplusplus
}
#endif
#define lseek64 _lseeki64
#define off64_t __int64
#define stat64 _stat64
#define fstat64 _fstat64
#define open64 open
#ifdef __cplusplus
extern "C" {
#endif
int fcntl(int fd, int cmd, ...);
int fchmod(int fd, int mode);
int hds_mkdir(const char *p, int mode);
int hds_pipe(int fds[2]);
int pipe2(int fds[2], int flags);
int hds_poll(struct pollfd *fds, unsigned long n, int timeout);
void hds_poll_eveniment(int fd, int da);   /* PUB2112A: fd is a Windows event (the bus of GStreamer), not a socket: poll() asks the event */
int hds_read(int fd, void *buf, unsigned n);
int hds_write(int fd, const void *buf, unsigned n);
int hds_close(int fd);
int socketpair(int d, int t, int p, int sv[2]);
char *hds_strcasestr(const char *h, const char *n);
int eventfd(unsigned v, int flags);
int dirfd(void *d);
ssize_t readlinkat(int fd, const char *p, char *b, size_t n);
int settimeofday(const struct timeval *tv, const void *tz);
int ioctl(int fd, unsigned long req, ...);
ssize_t readlink(const char *path, char *buf, size_t n);
int setenv(const char *n, const char *v, int overwrite);
int unsetenv(const char *n);
long sysconf(int name);
#define _SC_PAGESIZE 30
#define _SC_NPROCESSORS_ONLN 84
struct sockaddr_un { unsigned short sun_family; char sun_path[108]; };
#ifndef AF_UNIX
#define AF_UNIX 1
#endif
typedef struct { int si_signo, si_code, si_pid, si_uid; } siginfo_t;
struct sigaction { void (*sa_handler)(int); void (*sa_sigaction)(int, siginfo_t*, void*); unsigned long sa_mask; int sa_flags; };
int sigaction(int sig, const struct sigaction *a, struct sigaction *old);
#define SA_RESTART 0

/* --- procese, semnale, diverse (implementare in win/src/hdswin.cpp) --- */
typedef int pid_t_hds;
#define vfork() (-1)
pid_t_hds waitpid(pid_t_hds p, int *st, int opt);
int kill(pid_t_hds p, int sig);
#define WNOHANG 1
#define WIFEXITED(s) 1
#define WEXITSTATUS(s) ((s)&0xff)
#define WIFSIGNALED(s) 0
#define WTERMSIG(s) 0
pid_t_hds setsid(void);
int nice(int n);
char *realpath(const char *p, char *res);
int posix_fadvise(int fd, long long off, long long len, int adv);
#define POSIX_FADV_DONTNEED 4
#define POSIX_FADV_SEQUENTIAL 2
#define POSIX_FADV_NORMAL 0
#define POSIX_FADV_RANDOM 1
#define POSIX_FADV_WILLNEED 3
long syscall(long n, ...);
#define SYS_gettid 186
#define SYS_ioprio_set 251
#define SYS_ioprio_get 252
int pause(void);
int sigemptyset(unsigned long *s);
#define SHUT_RDWR SD_BOTH
#define SHUT_WR SD_SEND
#ifndef MSG_DONTWAIT
#define MSG_DONTWAIT 0 /* one byte on a local pair: it never waits */
#endif
int hds_fsync(int fd);
FILE *open_memstream(char **text, size_t *marime); /* not there: NULL, and db.cpp writes the list directly */
#define O_DIRECTORY 0
#define DT_REG 8
#define DT_DIR 4
#define DT_UNKNOWN 0
#define DT_LNK 10
struct ucred { int pid; unsigned uid, gid; };
#define SO_PEERCRED 17
int accept4(int s, struct sockaddr *a, int *l, int flags);
void *mmap(void *a, size_t len, int prot, int flags, int fd, long long off);
int munmap(void *a, size_t len);
struct statfs { long f_type; long f_bsize; unsigned long long f_blocks, f_bfree, f_bavail, f_files, f_ffree; };
int statfs(const char *p, struct statfs *s);
int fstatfs(int fd, struct statfs *s);
int tcsetattr(int fd, int a, const void *t);
int tcgetattr(int fd, void *t);
#define TCSANOW 0
#define WRDE_NOSPACE 1
#define WRDE_BADCHAR 2
#define WRDE_BADVAL 3
#define WRDE_CMDSUB 4
#define WRDE_SYNTAX 5
#define WRDE_UNDEF 6
#ifdef __cplusplus
}
#endif
#define mkdir(p,m) hds_mkdir(p,m)
#define poll hds_poll
#define pipe hds_pipe
#endif /* _WIN32 */
#endif
