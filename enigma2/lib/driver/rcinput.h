/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#ifndef __rcdbox_h
#define __rcdbox_h

#include <lib/driver/rc.h>
#include <lib/driver/hdstaste.h>
#include <lib/base/hdscalculator.h>

struct input_event;

class eRCDeviceInputDev: public eRCDevice
{
	int iskeyboard;
	bool ismouse;	/* HDSatelit: relative pointer (REL_X, REL_Y, BTN_LEFT): a mouse, a touchpad, an air mouse */
	/* HDSatelit: drumul tastei (greseala 1231), vezi masoaraTasta in rcinput.cpp */
	long long m_ultimaApasare;
	unsigned m_apasari, m_intarziate, m_lipite;
	long long m_maxIntarziere;
	void masoaraTasta(const struct input_event *ev);
	/* HDSatelit (DIG1312A): repetarea unei taste neapasate devine apasare (lib/driver/hdstaste.h) */
	hdstaste::Forma m_forma;
	static bool s_windowKeyboards;
#if HDS_CALCULATOR
	/* LNX3112A: HD Satelit Linux is a window among others: the mouse, the touchpad, the power button of the computer belong to its desktop */
	bool m_desktop = false;
	static bool ofTheDesktop(const std::string &id, eRCInputEventDriver *driver);
#endif
public:
	/* OSL2812A: the SDL window (HD Satelit OS, Linux, HK1) gives the keys of the keyboards, see handleCode */
	static void windowTakesKeyboards() { s_windowKeyboards = true; }
	void handleCode(long code);
	eRCDeviceInputDev(eRCInputEventDriver *driver);
	const char *getDescription() const;
	void setExclusive(bool);
	bool isKeyboard() const { return iskeyboard; }
};

#endif
