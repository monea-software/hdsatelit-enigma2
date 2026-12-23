/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * IPaudio+ 5.0 passes one audio URL and leaves video to the service player.
 * BusyBox killall with an absolute path matches /proc/PID/exe, so this
 * executable must stay alive while the image's FFmpeg owns the ALSA device.
 */
#include <errno.h>
#include <signal.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <unistd.h>

int main(int argc, char **argv)
{
	static const char prefix[] = "-http=";
	if (argc != 2 || strncmp(argv[1], prefix, sizeof(prefix) - 1))
		return 2;
	const char *url = argv[1] + sizeof(prefix) - 1;
	if (!*url)
		return 2;

	if (signal(SIGCHLD, SIG_DFL) == SIG_ERR)
		return 1;
	const pid_t owner = getpid();
	const pid_t player = fork();
	if (player < 0)
		return 1;
	if (!player)
	{
		/* Cover STOP both before and after the kernel arms the signal. */
		if (prctl(PR_SET_PDEATHSIG, SIGKILL, 0, 0, 0) < 0 || getppid() != owner)
			_exit(1);
		execl("/usr/bin/ffmpeg", "ffmpeg", "-nostdin", "-loglevel", "quiet",
			"-i", url, "-map", "0:a:0", "-vn", "-ac", "2", "-ar", "48000",
			"-c:a", "pcm_s16le", "-f", "alsa", "default", (char *)NULL);
		_exit(127);
	}

	int status;
	while (waitpid(player, &status, 0) < 0)
		if (errno != EINTR)
			return 1;
	if (WIFEXITED(status))
		return WEXITSTATUS(status);
	return WIFSIGNALED(status) ? 128 + WTERMSIG(status) : 1;
}
