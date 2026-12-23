/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __lib_python_connections_h
#define __lib_python_connections_h

#include <libsig_comp.h>
#include <utility>
#include <initializer_list>

#include <lib/python/python.h>

class PSignal
{
protected:
	ePyObject m_list;
public:
	PSignal();
	~PSignal();
	void callPython(SWIG_PYOBJECT(ePyObject) tuple);
#ifndef SWIG
	PyObject *getSteal(bool clear=false);
	/* HDSatelit: has at least one Python function bound (eRCMapper does not stop keys without a listener) */
	bool hasPython() { return m_list && PyList_Size(m_list) > 0; }
#endif
	PyObject *get();
};

inline PyObject *PyFrom(int v)
{
	return PyLong_FromLong(v);
}

inline PyObject *PyFrom(const char *c)
{
	/* HDSatelit: a string that is not good UTF-8 (e.g., a device name cut in the middle of a
	   character) gave NULL in the tuple; now broken characters are replaced, and NULL no longer comes out */
	PyObject *r = c ? PyUnicode_DecodeUTF8(c, (Py_ssize_t)strlen(c), "replace") : NULL;
	if (!r)
	{
		if (PyErr_Occurred())
			PyErr_Print();
		r = PyUnicode_FromString("");
	}
	return r;
}

/* HDSatelit: the output of a console program (eConsoleAppContainer) goes to Python as bytes with the length read, like
   on the other Python 3 images: the plugins written for them do data.decode() or b"" + data, and the data can hold
   zero bytes (a picture) or a UTF-8 character cut between two reads. */
inline PyObject *PyFrom(const std::pair<const char*, int> &p)
{
	PyObject *r = PyBytes_FromStringAndSize(p.first, p.first && p.second > 0 ? p.second : 0);
	if (!r)
	{
		if (PyErr_Occurred())
			PyErr_Print();
		r = PyBytes_FromStringAndSize("", 0);
	}
	return r;
}

/* Take value references. A failure does not arrive as NULL in the callback. */
inline PyObject *signalArgs(std::initializer_list<PyObject *> values)
{
	PyObject *args = PyTuple_New(values.size());
	bool ok = args != NULL;
	Py_ssize_t index = 0;
	for (PyObject *value : values)
	{
		if (args && value)
			PyTuple_SET_ITEM(args, index, value);
		else if (value)
			Org_Py_DECREF(value);
		if (!value)
			ok = false;
		++index;
	}
	if (!ok)
	{
		if (args)
			Org_Py_DECREF(args);
		if (PyErr_Occurred())
			PyErr_Print();
		return NULL;
	}
	return args;
}

/*
 * PSIGNAL_DUPA_PYTHON (HDSatelit, FXC1, 28.11.2026; JRN1 A2, sf8008 0.7.9, signal 11 at enigma2+0x12e0b4): a Python function called
 * by the signal can free the very object holding the signal. ePicLoad.PictureData: the picture function deletes or replaces
 * the ePicLoad object (in the log "[Picload] decode thread ... got quit msg", "thread joined" right before the crash), and
 * after returning the sigc emission below read the signal from the freed memory. When the signal does not also have C++
 * functions bound (found BEFORE Python), there is nothing left to call after Python, so the object is no longer touched.
 * With C++ functions bound, the behavior remains as before.
 */
/* Native emitters can enter with a detached Python thread state. Acquire
 * before converting arguments and release after the last Python reference,
 * even on allocation failure. Native slots keep the caller's original state.
 * Never attach a detached thread once CPython starts finalizing. */
template <class R>
class PSignal0: public PSignal, public sigc::signal<R()>
{
public:
	R operator()()
	{
		if (m_list && Py_IsInitialized()
#if PY_VERSION_HEX >= 0x030D0000
			&& !Py_IsFinalizing()
#endif
		)
		{
			const bool cpp = !this->empty(); /* FXC1: read before Python functions (see PSIGNAL_DUPA_PYTHON) */
			const PyGILState_STATE gil = PyGILState_Ensure();
			PyObject *pArgs = signalArgs({});
			if (pArgs)
			{
				callPython(pArgs);
				Org_Py_DECREF(pArgs);
			}
			PyGILState_Release(gil);
			if (!cpp)
				return R();
		}
		return sigc::signal<R()>::operator()();
	}
};

template <class R, class V0>
class PSignal1: public PSignal, public sigc::signal<R(V0)>
{
public:
	R operator()(V0 a0)
	{
		if (m_list && Py_IsInitialized()
#if PY_VERSION_HEX >= 0x030D0000
			&& !Py_IsFinalizing()
#endif
		)
		{
			const bool cpp = !this->empty(); /* FXC1: read before Python functions (see PSIGNAL_DUPA_PYTHON) */
			const PyGILState_STATE gil = PyGILState_Ensure();
			PyObject *pArgs = signalArgs({PyFrom(a0)});
			if (pArgs)
			{
				callPython(pArgs);
				Org_Py_DECREF(pArgs);
			}
			PyGILState_Release(gil);
			if (!cpp)
				return R();
		}
		return sigc::signal<R(V0)>::operator()(a0);
	}
};

template <class R, class V0, class V1>
class PSignal2: public PSignal, public sigc::signal<R(V0, V1)>
{
public:
	R operator()(V0 a0, V1 a1)
	{
		if (m_list && Py_IsInitialized()
#if PY_VERSION_HEX >= 0x030D0000
			&& !Py_IsFinalizing()
#endif
		)
		{
			const bool cpp = !this->empty(); /* FXC1: read before Python functions (see PSIGNAL_DUPA_PYTHON) */
			const PyGILState_STATE gil = PyGILState_Ensure();
			PyObject *pArgs = signalArgs({PyFrom(a0), PyFrom(a1)});
			if (pArgs)
			{
				callPython(pArgs);
				Org_Py_DECREF(pArgs);
			}
			PyGILState_Release(gil);
			if (!cpp)
				return R();
		}
		return sigc::signal<R(V0, V1)>::operator()(a0, a1);
	}
};

template <class R, class V0, class V1, class V2>
class PSignal3: public PSignal, public sigc::signal<R(V0, V1, V2)>
{
public:
	R operator()(V0 a0, V1 a1, V2 a2)
	{
		if (m_list && Py_IsInitialized()
#if PY_VERSION_HEX >= 0x030D0000
			&& !Py_IsFinalizing()
#endif
		)
		{
			const bool cpp = !this->empty(); /* FXC1: read before Python functions (see PSIGNAL_DUPA_PYTHON) */
			const PyGILState_STATE gil = PyGILState_Ensure();
			PyObject *pArgs = signalArgs({PyFrom(a0), PyFrom(a1), PyFrom(a2)});
			if (pArgs)
			{
				callPython(pArgs);
				Org_Py_DECREF(pArgs);
			}
			PyGILState_Release(gil);
			if (!cpp)
				return R();
		}
		return sigc::signal<R(V0, V1, V2)>::operator()(a0, a1, a2);
	}
};

#endif
