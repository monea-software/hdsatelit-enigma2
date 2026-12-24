/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#include <lib/base/console.h>
#include <lib/base/eerror.h>
#include <sys/vfs.h> // for statfs
#include <unistd.h>
#include <signal.h>
#include <errno.h>
#include <poll.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <fcntl.h>

#ifdef _WIN32
/* HD Satelit Windows: procesele se pornesc cu CreateProcess (win/src/hdswin.cpp), nu cu vfork */
extern "C" int hds_spawn(const char *cmd, const char *const argv[], const char *cwd, int pfd[3]);
int bidirpipe(int pfd[], const char *cmd , const char * const argv[], const char *cwd )
{
	return hds_spawn(cmd, argv, cwd, pfd);
}
#else
int bidirpipe(int pfd[], const char *cmd , const char * const argv[], const char *cwd )
{
	int pfdin[2] = {-1, -1};  /* from child to parent */
	int pfdout[2] = {-1, -1}; /* from parent to child */
	int pfderr[2] = {-1, -1}; /* stderr from child to parent */
	int pid;       /* child's pid */

	if ( pipe(pfdin) == -1 || pipe(pfdout) == -1 || pipe(pfderr) == -1)
		goto failed;
	for (int i = 0; i < 2; ++i)
	{
		if (fcntl(pfdin[i], F_SETFD, FD_CLOEXEC) < 0 ||
			fcntl(pfdout[i], F_SETFD, FD_CLOEXEC) < 0 ||
			fcntl(pfderr[i], F_SETFD, FD_CLOEXEC) < 0)
			goto failed;
	}

	if ( ( pid = vfork() ) == -1 )
		goto failed;
	else if (pid == 0) /* child process */
	{
		setsid();
		if ( close(0) == -1 || close(1) == -1 || close(2) == -1 )
			_exit(0);

		if (dup(pfdout[0]) != 0 || dup(pfdin[1]) != 1 || dup(pfderr[1]) != 2 )
			_exit(0);

		if (close(pfdout[0]) == -1 || close(pfdout[1]) == -1 ||
				close(pfdin[0]) == -1 || close(pfdin[1]) == -1 ||
				close(pfderr[0]) == -1 || close(pfderr[1]) == -1 )
			_exit(0);

		for (unsigned int i=3; i < 90; ++i )
			close(i);

		if (cwd)
			{ if (chdir(cwd) < 0) _exit(1); } /* never run the command in another directory */

		execvp(cmd, (char * const *)argv); 
				/* the vfork will actually suspend the parent thread until execvp is called. thus it's ok to use the shared arg/cmdline pointers here. */
		_exit(127); /* program not found or not executable: same code as /bin/sh gives, not a false success */
	}
	close(pfdout[0]);
	close(pfdin[1]);
	close(pfderr[1]);

	pfd[0] = pfdin[0];
	pfd[1] = pfdout[1];
	pfd[2] = pfderr[0];

	return(pid);
failed:
	{
		const int saved = errno;
		for (int i = 0; i < 2; ++i)
		{
			if (pfdin[i] >= 0) close(pfdin[i]);
			if (pfdout[i] >= 0) close(pfdout[i]);
			if (pfderr[i] >= 0) close(pfderr[i]);
		}
		errno = saved;
		return -1;
	}
}

#endif

DEFINE_REF(eConsoleAppContainer);

eConsoleAppContainer::eConsoleAppContainer()
:pid(-1), killstate(0)
{
	for (int i=0; i < 3; ++i)
	{
		fd[i]=-1;
		filefd[i]=-1;
	}
}

int eConsoleAppContainer::setCWD( const char *path )
{
	struct stat dir_stat;

	if (stat(path, &dir_stat) == -1)
		return -1;

	if (!S_ISDIR(dir_stat.st_mode))
		return -2;

	m_cwd = path;
	return 0;
}

int eConsoleAppContainer::execute( const char *cmd )
{
	int argc = 3;
	const char *argv[argc + 1];
	argv[0] = "/bin/sh";
	argv[1] = "-c";
	argv[2] = cmd;
	argv[argc] = NULL;

	return execute(argv[0], argv);
}

int eConsoleAppContainer::execute(const char *cmdline, const char * const argv[])
{
	if (running())
		return -1;

	pid=-1;
	killstate=0;

	// get one read ,one write and the err pipe to the prog..
	pid = bidirpipe(fd, cmdline, argv, m_cwd.length() ? m_cwd.c_str() : 0);

	if ( pid == -1 )
		return -3;

//	eDebug("pipe in = %d, out = %d, err = %d", fd[0], fd[1], fd[2]);

	::fcntl(fd[0], F_SETFL, O_NONBLOCK);
	::fcntl(fd[1], F_SETFL, O_NONBLOCK);
	::fcntl(fd[2], F_SETFL, O_NONBLOCK);
	in = eSocketNotifier::create(eApp, fd[0], eSocketNotifier::Read|eSocketNotifier::Priority|eSocketNotifier::Hungup );
	out = eSocketNotifier::create(eApp, fd[1], eSocketNotifier::Write, false);  
	err = eSocketNotifier::create(eApp, fd[2], eSocketNotifier::Read|eSocketNotifier::Priority|eSocketNotifier::Hungup );
	CONNECT(in->activated, eConsoleAppContainer::readyRead);
	CONNECT(out->activated, eConsoleAppContainer::readyWrite);
	CONNECT(err->activated, eConsoleAppContainer::readyErrRead);
	in->m_clients.push_back(this);
	out->m_clients.push_back(this);
	err->m_clients.push_back(this);

	return 0;
}

eConsoleAppContainer::~eConsoleAppContainer()
{
	kill();
}

void eConsoleAppContainer::kill()
{
	if ( killstate != -1 && pid != -1 )
	{
		eDebug("user kill(SIGKILL) console App");
		killstate=-1;
		/*
		 * Use a negative pid value, to signal the whole process group
		 * ('pid' might not even be running anymore at this point)
		 */
		::kill(-pid, SIGKILL);
		closePipes();
	}
	while( outbuf.size() ) // cleanup out buffer
	{
		queue_data d = outbuf.front();
		outbuf.pop();
		delete [] d.data;
	}
	in = 0;
	out = 0;
	err = 0;

	for (int i=0; i < 3; ++i)
	{
		if ( filefd[i] >= 0 )
		{
			close(filefd[i]);
			filefd[i] = -1;
		}
	}
}

void eConsoleAppContainer::sendCtrlC()
{
	if ( killstate != -1 && pid != -1 )
	{
		eDebug("user send SIGINT(Ctrl-C) to console App");
		/*
		 * Use a negative pid value, to signal the whole process group
		 * ('pid' might not even be running anymore at this point)
		 */
		::kill(-pid, SIGINT);
	}
}

void eConsoleAppContainer::sendEOF()
{
	if (out)
		out->stop();
	if (fd[1] != -1)
	{
		::close(fd[1]);
		fd[1]=-1;
	}
}

void eConsoleAppContainer::closePipes()
{
	if (in)
		in->stop();
	if (out)
		out->stop();
	if (err)
		err->stop();
	if (fd[0] != -1)
	{
		::close(fd[0]);
		fd[0]=-1;
	}
	if (fd[1] != -1)
	{
		::close(fd[1]);
		fd[1]=-1;
	}
	if (fd[2] != -1)
	{
		::close(fd[2]);
		fd[2]=-1;
	}
	eDebug("pipes closed");
	while( outbuf.size() ) // cleanup out buffer
	{
		queue_data d = outbuf.front();
		outbuf.pop();
		delete [] d.data;
	}
	in = 0; out = 0; err = 0;
	pid = -1;
}

void eConsoleAppContainer::readyRead(int what)
{
	bool hungup = what & eSocketNotifier::Hungup;
	if (what & (eSocketNotifier::Priority|eSocketNotifier::Read))
	{
//		eDebug("what = %d");
		char buf[2049];
		int rd;
		while((rd = read(fd[0], buf, 2048)) > 0)
		{
			buf[rd]=0;
			/* HDSatelit: the bytes read with their number, not a C string (zero bytes, Python gets bytes) */
			std::pair<const char*, int> data(buf, rd);
			/*emit*/ dataAvail(data);
			stdoutAvail(data);
			if ( filefd[1] >= 0 )
				{ if (::write(filefd[1], buf, rd) < 0) eDebug("[eConsoleAppContainer] write to output file failed (%m)"); }
			if (!hungup)
				break;
		}
	}
	readyErrRead(eSocketNotifier::Priority|eSocketNotifier::Read); /* be sure to flush all data which might be already written */
	if (hungup)
	{
		eDebug("child has terminated");
		/* closePipes() sets pid to -1: keep the child's pid, or waitpid(-1) would reap any other child of enigma2
		 * and appClosed would get that child's exit status (a failed command reported as success) */
		pid_t child = pid;
		closePipes();
		int childstatus;
		int retval = killstate;
		/*
		 * We have to call 'wait' on the child process, in order to avoid zombies.
		 * Also, this gives us the chance to provide better exit status info to appClosed.
		 */
		if (child > 0 && ::waitpid(child, &childstatus, 0) > 0)
		{
			if (WIFEXITED(childstatus))
			{
				retval = WEXITSTATUS(childstatus);
			}
			else if (WIFSIGNALED(childstatus) && killstate != -1)
			{
				/* HDSatelit: un proces oprit de un semnal pe care nu l-am trimis noi nu a reusit. Inainte ramanea
				 * killstate (0): ntpd -q oprit de alarma lui, fara internet dupa o pana de curent, era luat drept ora
				 * pusa, iar ceasul a ramas 2 h 19 min in urma (17.10). Codul ca la shell: 128 + semnalul. */
				retval = 128 + WTERMSIG(childstatus);
			}
		}
		/*emit*/ appClosed(retval);
	}
}

void eConsoleAppContainer::readyErrRead(int what)
{
	if (what & (eSocketNotifier::Priority|eSocketNotifier::Read))
	{
//		eDebug("what = %d");
		char buf[2049];
		int rd;
		while((rd = read(fd[2], buf, 2048)) > 0)
		{
/*			for ( int i = 0; i < rd; i++ )
				eDebug("%d = %c (%02x)", i, buf[i], buf[i] );*/
			buf[rd]=0;
			std::pair<const char*, int> data(buf, rd);
			/*emit*/ dataAvail(data);
			stderrAvail(data);
		}
	}
	/* the end of the child is handled on stdout (readyRead); a closed stderr is only no longer watched */
	if ((what & eSocketNotifier::Hungup) && err)
		err->stop();
}

void eConsoleAppContainer::write( const char *data, int len )
{
	char *tmp = new char[len];
	memcpy(tmp, data, len);
	outbuf.push(queue_data(tmp,len));
	if (out)
		out->start();
}

void eConsoleAppContainer::readyWrite(int what)
{
	if (what&eSocketNotifier::Write && outbuf.size() )
	{
		queue_data &d = outbuf.front();
		int wr = ::write( fd[1], d.data+d.dataSent, d.len-d.dataSent );
		if (wr < 0)
			eDebug("eConsoleAppContainer write failed (%m)");
		else
			d.dataSent += wr;
		if (d.dataSent == d.len)
		{
			char *data = d.data;
			outbuf.pop();
			delete [] data;
			if ( filefd[0] == -1 )
			{
				if (outbuf.empty() && out)
					out->stop();
				/* emit */ dataSent(0);
				return; /* callbacks may delete this container */
			}
		}
	}
	if ( !outbuf.size() )
	{
		if ( filefd[0] >= 0 )
		{
			char readbuf[32*1024];
			int rsize = read(filefd[0], readbuf, 32*1024);
			if ( rsize > 0 )
				write(readbuf, rsize);
			else
			{
				close(filefd[0]);
				filefd[0] = -1;
				sendEOF();
				eDebug("readFromFile done - closing eConsoleAppContainer stdin pipe");
				dataSent(0);
				return; /* the callback may destroy this container or start another command */
			}
		}
		else
			out->stop();
	}
}

#include "structmember.h"

extern "C" {

struct eConsolePy
{
	PyObject_HEAD
	eConsoleAppContainer *cont;
	PyObject *in_weakreflist; /* List of weak references */
};

static PyObject *
eConsolePy_dataAvail(eConsolePy *self, void *closure)
{
	return self->cont->dataAvail.get();
}

static PyObject *
eConsolePy_stdoutAvail(eConsolePy *self, void *closure)
{
	return self->cont->stdoutAvail.get();
}

static PyObject *
eConsolePy_stderrAvail(eConsolePy *self, void *closure)
{
	return self->cont->stderrAvail.get();
}

static PyObject *
eConsolePy_dataSent(eConsolePy *self, void *closure)
{
	return self->cont->dataSent.get();
}

static PyObject *
eConsolePy_appClosed(eConsolePy *self, void *closure)
{
	return self->cont->appClosed.get();
}

static PyGetSetDef eConsolePy_getseters[] = {
	{"dataAvail",
	 (getter)eConsolePy_dataAvail, (setter)0,
	 "dataAvail callback list",
	 NULL},
	{"stdoutAvail",
	 (getter)eConsolePy_stdoutAvail, (setter)0,
	 "stdoutAvail callback list",
	 NULL},
	{"stderrAvail",
	 (getter)eConsolePy_stderrAvail, (setter)0,
	 "stderrAvail callback list",
	 NULL},
	{"dataSent",
	 (getter)eConsolePy_dataSent, (setter)0,
	 "dataSent callback list",
	 NULL},
	{"appClosed",
	 (getter)eConsolePy_appClosed, (setter)0,
	 "appClosed callback list",
	 NULL},
	{NULL} /* Sentinel */
};

static int
eConsolePy_traverse(eConsolePy *self, visitproc visit, void *arg)
{
	PyObject *obj = self->cont->dataAvail.getSteal();
	if (obj) {
		Py_VISIT(obj);
	}
	obj = self->cont->stdoutAvail.getSteal();
	if (obj) {
		Py_VISIT(obj);
	}
	obj = self->cont->stderrAvail.getSteal();
	if (obj) {
		Py_VISIT(obj);
	}
	obj = self->cont->dataSent.getSteal();
	if (obj) {
		Py_VISIT(obj);
	}
	obj = self->cont->appClosed.getSteal();
	if (obj) {
		Py_VISIT(obj);
	}
	return 0;
}

static int
eConsolePy_clear(eConsolePy *self)
{
	PyObject *obj = self->cont->dataAvail.getSteal(true);
	if (obj) {
		Py_CLEAR(obj);
	}
	obj = self->cont->stdoutAvail.getSteal(true);
	if (obj) {
		Py_CLEAR(obj);
	}
	obj = self->cont->stderrAvail.getSteal(true);
	if (obj) {
		Py_CLEAR(obj);
	}
	obj = self->cont->dataSent.getSteal(true);
	if (obj) {
		Py_CLEAR(obj);
	}
	obj = self->cont->appClosed.getSteal(true);
	if (obj) {
		Py_CLEAR(obj);
	}
	return 0;
}

static void
eConsolePy_dealloc(eConsolePy* self)
{
	if (self->in_weakreflist != NULL)
		PyObject_ClearWeakRefs((PyObject *) self);
	eConsolePy_clear(self);
	self->cont->Release();
	Py_TYPE(self)->tp_free((PyObject*)self);
}

static PyObject *
eConsolePy_new(PyTypeObject *type, PyObject *args, PyObject *kwds)
{
	eConsolePy *self = (eConsolePy *)type->tp_alloc(type, 0);
	self->cont = new eConsoleAppContainer();
	self->cont->AddRef();
	self->in_weakreflist = NULL;
	return (PyObject *)self;
}

static PyObject *
eConsolePy_running(eConsolePy* self)
{
	PyObject *ret = NULL;
	ret = self->cont->running() ? Py_True : Py_False;
	Org_Py_INCREF(ret);
	return ret;
}

static void eConsolePy_restartMark(PyObject *args)
{
	// The native type is immutable; direct execute calls bypass Python wrappers.
	// Inspect only candidates and let the common helper identify the caller.
	bool target = false, signal = false;
	for (Py_ssize_t i = 0; i < PyTuple_Size(args); ++i)
	{
		PyObject *arg = PyTuple_GET_ITEM(args, i);
		if (!PyUnicode_Check(arg))
			return;
		const char *text = PyUnicode_AsUTF8(arg);
		if (!text)
		{
			PyErr_Clear();
			return;
		}
		target = target || strstr(text, "enigma2");
		signal = signal || strstr(text, "kill");
	}
	if (!target || !signal)
		return;
	PyObject *module = PyImport_ImportModule("Components.HdsRepornireCeruta");
	if (module)
	{
		PyObject *result = PyObject_CallMethod(module, "vede", "(O)", args);
		if (result)
			Org_Py_DECREF(result);
		Org_Py_DECREF(module);
	}
	// Diagnostics must never prevent the original command from running.
	if (PyErr_Occurred())
		PyErr_Clear();
}

static PyObject *
eConsolePy_execute(eConsolePy* self, PyObject *argt)
{
	Py_ssize_t argc = PyTuple_Size(argt);
	if (argc > 1)
	{
		const char *argv[argc + 1];
		int argpos=0;
		while(argpos < argc)
		{
			PyObject *arg = PyTuple_GET_ITEM(argt, argpos);
			if (!PyUnicode_Check(arg))
			{
				char err[255];
				if (argpos)
					snprintf(err, 255, "arg %d is not a string", argpos);
				else
					snprintf(err, 255, "cmd is not a string!");
				PyErr_SetString(PyExc_TypeError, err);
				return NULL;
			}
			Py_ssize_t len;
			argv[argpos] = PyUnicode_AsUTF8AndSize(arg, &len);
			/* a text that is not valid UTF-8 (a surrogate from a file name) or that holds a zero byte would leave
			   the argument list cut short: nothing is started, the caller gets the exception */
			if (!argv[argpos])
				return NULL;
			if ((size_t)len != strlen(argv[argpos]))
			{
				PyErr_Format(PyExc_ValueError, "arg %d contains a zero byte", argpos);
				return NULL;
			}
			argpos++;
		}
		argv[argpos] = 0;
		eConsolePy_restartMark(argt);
		return PyLong_FromLong(self->cont->execute(argv[0], argv+1));
	}
	else
	{
		const char *str;
		if (PyArg_ParseTuple(argt, "s", &str))
		{
			eConsolePy_restartMark(argt);
			return PyLong_FromLong(self->cont->execute(str));
		}
		PyErr_SetString(PyExc_TypeError,
			"cmd is not a string!");
	}
	return NULL;
}

static PyObject *
eConsolePy_write(eConsolePy* self, PyObject *args)
{
	/* HDSatelit: text (written as UTF-8) or bytes (bytes, bytearray, anything with a byte buffer), like the plugins
	   written for the other Python 3 images send. The optional length counts in the units of the object (characters
	   of a text, as len() gives them, bytes of a buffer) and never goes past its end: the old ("si") form read as
	   many bytes as the caller said, past the end of the text, and Ipkg gives len() of a text, not its UTF-8 size. */
	PyObject *ob = NULL;
	Py_ssize_t len = -1;
	if (!PyArg_ParseTuple(args, "O|n", &ob, &len))
	{
		PyErr_SetString(PyExc_TypeError,
			"1st arg must be a string or bytes, optionaly 2nd arg can be the length");
		return NULL;
	}
	if (PyUnicode_Check(ob))
	{
		PyObject *part = NULL;
		if (len >= 0 && len < PyUnicode_GetLength(ob))
		{
			part = PyUnicode_Substring(ob, 0, len);
			if (!part)
				return NULL;
		}
		Py_ssize_t size = 0;
		/* a text that cannot be encoded as UTF-8 (surrogates from a file name): the caller gets that exception */
		const char *data = PyUnicode_AsUTF8AndSize(part ? part : ob, &size);
		if (data)
			self->cont->write(data, (int)size);
		if (part)
			Org_Py_DECREF(part);
		if (!data)
			return NULL;
		Py_RETURN_NONE;
	}
	Py_buffer view;
	if (PyObject_GetBuffer(ob, &view, PyBUF_SIMPLE) < 0)
	{
		PyErr_Clear();
		PyErr_SetString(PyExc_TypeError,
			"1st arg must be a string or bytes, optionaly 2nd arg can be the length");
		return NULL;
	}
	Py_ssize_t size = view.len;
	if (len >= 0 && len < size)
		size = len;
	/* an empty write is queued too, as before: the caller still gets dataSent */
	self->cont->write((const char *)view.buf, (int)size);
	PyBuffer_Release(&view);
	Py_RETURN_NONE;
}

static PyObject *
eConsolePy_getPID(eConsolePy* self)
{
	return PyLong_FromLong(self->cont->getPID());
}

static PyObject *
eConsolePy_setCWD(eConsolePy* self, PyObject *args)
{
	const char *path=0;
	if (!PyArg_ParseTuple(args, "s", &path))
		return NULL;
	self->cont->setCWD(path);
	Py_RETURN_NONE;
}

static PyObject *
eConsolePy_kill(eConsolePy* self)
{
	self->cont->kill();
	Py_RETURN_NONE;
}

static PyObject *
eConsolePy_sendCtrlC(eConsolePy* self)
{
	self->cont->sendCtrlC();
	Py_RETURN_NONE;
}

static PyObject *
eConsolePy_sendEOF(eConsolePy* self)
{
	self->cont->sendEOF();
	Py_RETURN_NONE;
}

static PyObject *
eConsolePy_dumpToFile(eConsolePy* self, PyObject *args)
{
	char *filename;
	if (!PyArg_ParseTuple(args, "s", &filename))
	{
		PyErr_SetString(PyExc_TypeError,
			"arg must be a string (filename)");
		return NULL;
	}
	else
	{
		int fd = open(filename, O_WRONLY|O_CREAT|O_TRUNC, 0644);
		self->cont->setFileFD(1, fd);
		eDebug("eConsoleAppContainer::dumpToFile open(%s, O_WRONLY|O_CREAT|O_TRUNC, 0644)=%d", filename, fd);
	}
	Py_RETURN_NONE;
}

static PyObject *
eConsolePy_readFromFile(eConsolePy* self, PyObject *args)
{
	char *filename;
	if (!PyArg_ParseTuple(args, "s", &filename))
	{
		PyErr_SetString(PyExc_TypeError,
			"arg must be a string (filename)");
		return NULL;
	}
	else
	{
		int fd = open(filename, O_RDONLY);
		if (fd >= 0)
		{
			char readbuf[32*1024];
			int rsize = read(fd, readbuf, 32*1024);
			self->cont->setFileFD(0, fd);
			eDebug("eConsoleAppContainer::readFromFile open(%s, O_RDONLY)=%d, read: %d", filename, fd, rsize);
			/* a read error (a directory, EIO) gave new char[-1], an abort; an empty write still starts the writer,
			   which reads the file again and sends EOF */
			self->cont->write(readbuf, rsize > 0 ? rsize : 0);
		}
		else
		{
			eDebug("eConsoleAppContainer::readFromFile %s not exist!", filename);
			self->cont->setFileFD(0, -1);
		}
	}
	Py_RETURN_NONE;
}

static PyMethodDef eConsolePy_methods[] = {
	{"setCWD", (PyCFunction)eConsolePy_setCWD, METH_VARARGS,
	 "set working dir"
	},
	{"execute", (PyCFunction)eConsolePy_execute, METH_VARARGS,
	 "execute command"
	},
	{"dumpToFile", (PyCFunction)eConsolePy_dumpToFile, METH_VARARGS,
	 "set output file"
	},
	{"readFromFile", (PyCFunction)eConsolePy_readFromFile, METH_VARARGS,
	 "set input file"
	},
	{"getPID", (PyCFunction)eConsolePy_getPID, METH_NOARGS,
	 "execute command"
	},
	{"kill", (PyCFunction)eConsolePy_kill, METH_NOARGS,
	 "kill application"
	},
	{"sendCtrlC", (PyCFunction)eConsolePy_sendCtrlC, METH_NOARGS,
	 "send Ctrl-C to application"
	},
	{"sendEOF", (PyCFunction)eConsolePy_sendEOF, METH_NOARGS,
	 "send EOF to application"
	},
	{"write", (PyCFunction)eConsolePy_write, METH_VARARGS,
	 "write data to application"
	},
	{"running", (PyCFunction)eConsolePy_running, METH_NOARGS,
	 "returns the running state"
	},
	{NULL}  /* Sentinel */
};

static PyTypeObject eConsolePyType = {
	PyVarObject_HEAD_INIT(NULL, 0)
	"eConsoleImpl.eConsoleAppContainer", /*tp_name*/
	sizeof(eConsolePy), /*tp_basicsize*/
	0, /*tp_itemsize*/
	(destructor)eConsolePy_dealloc, /*tp_dealloc*/
	0, /*tp_print*/
	0, /*tp_getattr*/
	0, /*tp_setattr*/
	0, /*tp_compare*/
	0, /*tp_repr*/
	0, /*tp_as_number*/
	0, /*tp_as_sequence*/
	0, /*tp_as_mapping*/
	0, /*tp_hash */
	0, /*tp_call*/
	0, /*tp_str*/
	0, /*tp_getattro*/
	0, /*tp_setattro*/
	0, /*tp_as_buffer*/
	Py_TPFLAGS_DEFAULT | Py_TPFLAGS_HAVE_GC, /*tp_flags*/
	"eConsoleAppContainer objects", /* tp_doc */
	(traverseproc)eConsolePy_traverse, /* tp_traverse */
	(inquiry)eConsolePy_clear, /* tp_clear */
	0, /* tp_richcompare */
	offsetof(eConsolePy, in_weakreflist), /* tp_weaklistoffset */
	0, /* tp_iter */
	0, /* tp_iternext */
	eConsolePy_methods, /* tp_methods */
	0, /* tp_members */
	eConsolePy_getseters, /* tp_getset */
	0, /* tp_base */
	0, /* tp_dict */
	0, /* tp_descr_get */
	0, /* tp_descr_set */
	0, /* tp_dictoffset */
	0, /* tp_init */
	0, /* tp_alloc */
	eConsolePy_new, /* tp_new */
};

static PyMethodDef module_methods[] = {
	{NULL}  /* Sentinel */
};

static struct PyModuleDef eConsoleImpl_module = {
	PyModuleDef_HEAD_INIT,
	"eConsoleImpl",
	"Module that implements eConsoleAppContainer with working cyclic garbage collection.",
	-1,
	module_methods
};

void eConsoleInit(void)
{
	PyObject* m = PyModule_Create(&eConsoleImpl_module);
	if (m != NULL && PyDict_SetItemString(PyImport_GetModuleDict(), "eConsoleImpl", m) < 0)
		m = NULL;

	if (m == NULL)
		return;

	if (!PyType_Ready(&eConsolePyType))
	{
		Org_Py_INCREF((PyObject*)&eConsolePyType);
		PyModule_AddObject(m, "eConsoleAppContainer", (PyObject*)&eConsolePyType);
	}
}
}
