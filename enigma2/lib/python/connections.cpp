/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <lib/python/connections.h>

PSignal::PSignal()
{
}

PSignal::~PSignal()
{
	/* objects destroyed at process exit can outlive Py_Finalize: never touch Python then */
	if (Py_IsInitialized())
		Py_XDECREF(m_list);
}

void PSignal::callPython(ePyObject tuple)
{
	if (!tuple)
	{
		if (PyErr_Occurred())
			PyErr_Print();
		return;
	}
	/* HDSatelit: we go on a copy of the list (a tuple holding one reference to each function). On the
	   live list, with the length taken only once, a function that removed itself or another from the list
	   during the call caused another function to be called twice, or the loop to read past the end of the
	   list and call a freed object (Remote control revision, P24: rawKey and captureEnded can have two
	   listeners, the screen and the web page). Now each function from the list at the beginning of the signal is
	   called only once and remains alive until the end; one added during the call enters from the next signal. */
	if (!m_list)
		return;
	ePyObject copy = PyList_AsTuple(m_list);
	if (!copy)
	{
		PyErr_Print();
		return;
	}
	Py_ssize_t size = PyTuple_GET_SIZE(copy);
	for (Py_ssize_t i = 0; i < size; ++i)
	{
		ePyObject b = PyTuple_GET_ITEM(copy, i);
		ePython::call(b, tuple);
	}
	Py_DECREF(copy);
}

PyObject *PSignal::get()
{
	if (!m_list)
		m_list = PyList_New(0);
	if (m_list)
		Py_INCREF(m_list);
	return m_list;
}

PyObject *PSignal::getSteal(bool clear)
{
	if (clear)
	{
		ePyObject ret = m_list;
		m_list = (PyObject*)0;
		return ret;
	}
	return m_list;
}
