/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#ifndef __lib_gui_eslider_h
#define __lib_gui_eslider_h

#include <lib/gui/ewidget.h>
#include <vector>

class eSlider: public eWidget
{
public:
	eSlider(eWidget *parent);
	~eSlider();
	void setValue(int val);
	void setStartEnd(int start, int end);
	void setRange(int min, int max);
	enum { orHorizontal, orVertical };
	void setOrientation(int orientation, int swapped = 0);
	void setBorderWidth(int pixel);
	void setBorderColor(const gRGB &color);
	void setForegroundColor(const gRGB &color);
	static void setForegroundGradientEnabled(int enabled);
	void setForegroundGradient(const gRGB &first, const gRGB &last, int vertical = 0);
	void setForegroundGradient(const gRGB &first, const gRGB &middle, const gRGB &last, int vertical = 0);
	/* Explicit opt-in of the image's own progress widgets. Other skins keep their gradients. */
	enum { HdsProgressNone, HdsProgressEpg, HdsProgressSignal };
	void setHdsProgressRole(int role);
	void setPixmap(gPixmap *pixmap);
	void setPixmap(ePtr<gPixmap> &pixmap);
		/* HDSatelit 0.7.4: a picture under the bar (the track; scrollbarBackgroundPicture of the skins written for other
		   images), drawn over the background, before the moving part */
	void setBackgroundPixmap(ePtr<gPixmap> &pixmap);
		/* HDSatelit 0.7.4: this slider is the scroll bar of a list (the window style colours Scrollbar*, not Slider*) */
	void setIsScrollbar(bool scrollbar) { m_is_scrollbar = scrollbar; }
protected:
	int event(int event, void *data=0, void *data2=0);
private:
	static bool m_gradient_enabled;
	enum eSliderEvent
	{
		evtChangedSlider = evtUserWidget
	};
	bool m_have_border_color;
	bool m_have_foreground_color;
	bool m_is_scrollbar;
	bool m_have_start;
	int m_min, m_max, m_value, m_start, m_orientation, m_orientation_swapped, m_border_width;
	ePtr<gPixmap> m_pixmap;
	ePtr<gPixmap> m_background_pixmap;
	
	gRegion m_currently_filled;
	gRGB m_border_color;
	gRGB m_foreground_color;
	std::vector<gRGB> m_gradient;
	int m_gradient_vertical;
	struct HdsGradient;
	HdsGradient *m_hds;
	void prepareHdsGradient();
	void paintHdsGradient(gPainter &painter, const eRect &filled);
};

#endif
