/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#include <lib/base/message.h>
#include <unistd.h>
#include <fcntl.h>
#include <lib/base/eerror.h>

eMessagePump::eMessagePump(int mt): eMessagePump(mt, false)
{
}

eMessagePump::eMessagePump(int mt, bool lazy): content(1024*1024), ismt(mt)
{
	fd[0] = fd[1] = -1;
	if (!lazy)
		openPipe();
}

bool eMessagePump::openPipe()
{
	if (fd[0] >= 0)
		return true;
	if (pipe(fd) < 0)
	{
		eWarning("[eMessagePump] pipe failed (%m)");
		fd[0] = fd[1] = -1;
		return false;
	}
	if (fcntl(fd[0], F_SETFD, FD_CLOEXEC) < 0 || fcntl(fd[1], F_SETFD, FD_CLOEXEC) < 0)
	{
		close(fd[0]);
		close(fd[1]);
		fd[0] = fd[1] = -1;
		return false;
	}
	return true;
}

void eMessagePump::closePipe()
{
	if (fd[0] >= 0)
	{
		/* A joined sender may have left a final message which no callback will consume. */
		if (fcntl(fd[0], F_SETFL, O_NONBLOCK) == 0)
		{
			char buffer[256];
			int count;
			while ((count = recv(buffer, sizeof(buffer))) > 0) {}
		}
		close(fd[0]);
	}
	if (fd[1] >= 0)
		close(fd[1]);
	fd[0] = fd[1] = -1;
}

eMessagePump::~eMessagePump()
{	
	if (ismt)
		content.lock(); // blocks until all messages are processed.
	close(fd[0]);
	close(fd[1]);
}

int eMessagePump::send(const void *data, int len)
{
	int wr = ::write(fd[1], data, len);
	if (ismt && wr > 0)
		content.lock(wr);
	return wr<0;
}

int eMessagePump::recv(void *data, int len)
{
	unsigned char*dst=(unsigned char*)data;
	int recv=::read(fd[0], dst, len);
	if (recv > 0 && ismt)
		content.unlock(recv);
	return recv;
}

int eMessagePump::getInputFD() const
{
	return fd[1];
}

int eMessagePump::getOutputFD() const
{
	return fd[0];
}
