#ifndef __lib_gui_evideo_h
#define __lib_gui_evideo_h

#include <lib/gui/elabel.h>
#include <lib/base/ebase.h>

class eVideoWidget: public eLabel
{
	eSize m_fb_size;
	int m_state;
	eRect m_user_rect;
	int m_decoder;
	ePtr<eTimer> m_position_retry_timer;
	int m_position_retry_count;
public:
	eVideoWidget(eWidget *parent);
	~eVideoWidget();
	void setDecoder(int target);
	void setFBSize(eSize size);
	/* Resubmit the visible rectangle after the decoder starts. */
	void refreshPosition();
	static bool isVideoWindowActive(int decoder);
#ifndef SWIG
	/* RPA0612A (AS568): primul eveniment video al canalului redat (servicedvb.cpp); pe DM900/DM920 ecranul intreg se
	   aplica din nou dupa el (lib/gui/evideo.cpp) */
	static void hdsDupaCadru(int decoder);
#endif
protected:
	int event(int event, void *data=0, void *data2=0);
	void updatePosition(int disable = 0);
	void retryPosition();
};

#endif
