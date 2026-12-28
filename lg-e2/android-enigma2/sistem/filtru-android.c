/* filtru-android (E2A2412A): a test program, never in the application: puts on itself the filter of system calls that Android puts on every ARM application
 * (allowed.h, from bionic's own lists: everything else ends the process with SIGSYS) and starts the rest of its command line. With it the start of the
 * system can be tried on any ARM Linux kernel, without a television.   filtru-android COMMAND ... */
#include <errno.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sys/prctl.h>
static const unsigned permise[] = {
#include PERMISE
};
#define N (sizeof permise / sizeof *permise)
int main(int n, char **a)
{
	static struct sock_filter f[2 * N + 8]; int k = 0;
	if (n < 2) return 2;
	f[k++] = (struct sock_filter)BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr));
	for (unsigned i = 0; i < N; i++) {
		f[k++] = (struct sock_filter)BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, permise[i], 0, 1);
		f[k++] = (struct sock_filter)BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW);
	}
	f[k++] = (struct sock_filter)BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_TRAP);
	struct sock_fprog p = {k, f};
	if (!getuid() && (setgid(10123) || setuid(10123))) { perror("uid"); return 1; }	/* the user of an application */
	if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p)) { perror("filtru"); return 1; }
	fprintf(stderr, "filtru-android: %u calls allowed\n", (unsigned)N);
	if (getenv("FILTRU_PRELOAD")) setenv("LD_PRELOAD", getenv("FILTRU_PRELOAD"), 1);		/* for the program only, not for this one */
	execv(a[1], a + 1);
	fprintf(stderr, "filtru-android: %s: %s\n", a[1], strerror(errno));
	return 127;
}
