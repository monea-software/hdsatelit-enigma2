/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __lib_service_listboxservice_h
#define __lib_service_listboxservice_h

#include <lib/gdi/gpixmap.h>
#include <lib/gui/elistbox.h>
#include <lib/gui/elistboxcontent.h>
#include <lib/service/iservice.h>
#include <lib/python/python.h>
#include <map>
#include <set>
#include <string>
#include <vector>

class eListboxServiceContent: public virtual iListboxContent
{
	DECLARE_REF(eListboxServiceContent);
public:
	eListboxServiceContent();
	~eListboxServiceContent();

	void addService(const eServiceReference &ref, bool beforeCurrent=false);
	void removeCurrent();
	/* HDSatelit 0.8.0 (OPT1): the first row of each reference in `refs` (one per line, as eServiceReference(text) reads
	   them) goes out of the list in one pass, like setCurrent + removeCurrent for each, without moving the selection
	   row by row; the cursor goes to the first row, call FillFinished after. Returns how many rows went out. */
	int hdsRemoveServices(const std::string &refs);
	void FillFinished();

	void setIgnoreService( const eServiceReference &service );
	void setRoot(const eServiceReference &ref, bool justSet=false);
	void getCurrent(eServiceReference &ref);
	PyObject *getList();
	PyObject *hdsServiceWindow(int limit);
	
	int getNextBeginningWithChar(char c);
	int getPrevMarkerPos();
	int getNextMarkerPos();
	
		/* support for marked services */
	void initMarked();
	void addMarked(const eServiceReference &ref);
	void removeMarked(const eServiceReference &ref);
	int isMarked(const eServiceReference &ref);

		/* services being recorded now, given from Python (the running record timers): in their rows the number and
		   the name use the color serviceRecorded (skin: colorServiceRecorded), when the skin sets it */
	void clearRecorded();
	void addRecorded(const eServiceReference &ref);
	int isRecorded(const eServiceReference &ref);

		/* services streamed to the network now (Components/HdsTransmisie.py), given from Python: a mark at the right
		   end of their rows (complex mode), also on the selected row: the pixmap picStreamed and the text of
		   setStreamedLabel, in the colors serviceStreamed / serviceStreamedSelected when the skin sets them */
	void clearStreamed();
	void addStreamed(const eServiceReference &ref);
	int isStreamed(const eServiceReference &ref);
	void setStreamedLabel(const std::string &label);

		/* this is NOT thread safe! */
	void markedQueryStart();
	int markedQueryNext(eServiceReference &ref);

	int lookupService(const eServiceReference &ref);
	void invalidateService(const eServiceReference &ref);
	void setCurrent(const eServiceReference &ref);

	enum {
		visModeSimple,
		visModeComplex
	};
	
	void setVisualMode(int mode);
	
		/* only in complex mode: */
	enum {
		celServiceNumber,
		celMarkerPixmap,
		celFolderPixmap,
		celServiceEventProgressbar,
		celServiceName,
		celServiceTypePixmap,
		celServiceInfo, // "now" event
		celElements
	};

	enum {
		picDVB_S,
		picDVB_T,
		picDVB_C,
		picServiceGroup,
		picFolder,
		picMarker,
		picServiceEventProgressbar,
		picStreamed,
		picElements
	};

	void setElementPosition(int element, eRect where);
	void setElementFont(int element, gFont *font);
	void setPixmap(int type, ePtr<gPixmap> &pic);
	
	void sort();

	int setCurrentMarked(bool);

	void setNumberOffset(int offset) { m_numberoffset = offset; }
		/* as OE-Alliance: the numbered markers (isNumberedMarker: the rows a fast scan puts in place of the operator's
		   unused numbers) are left out of the list while it is not edited, and still counted in the channel numbers.
		   Here they are left out when the list is filled (setRoot), so every index of the list stays a real row; a change
		   takes effect at the next fill (ChannelSelection fills the list again for the move mode, where they are shown). */
	void setHideNumberMarker(bool doHide) { m_hide_number_marker = doHide; }

	int getItemHeight() { return m_itemheight; }
	void setItemHeight(int height);
	void setItemsDistances(int distance);
	void setNonplayableMargins(int margin);
	void setFallbackEnabled(bool enabled);

	enum {
		markedForeground,
		markedForegroundSelected,
		markedBackground,
		markedBackgroundSelected,
		serviceNotAvail,
		serviceEventProgressbarColor,
		serviceEventProgressbarColorSelected,
		serviceEventProgressbarBorderColor,
		serviceEventProgressbarBorderColorSelected,
		serviceDescriptionColor,
		serviceDescriptionColorSelected,
		serviceRecorded,
		serviceStreamed,
		serviceStreamedSelected,
		serviceItemFallback,
		serviceSelectedFallback,
		serviceDescriptionColorFallback,
		serviceDescriptionColorSelectedFallback,
		colorElements
	};
	
	void setColor(int color, gRGB &col);
	void setProgressbarHeight(int height);
	void setProgressbarBorderWidth(int width);

		/* a short label at the right end of the rows whose service path contains `marker` (complex mode), e.g.
		   "127.0.0.1:8898/dab/" -> "DAB+"; drawn with the info font and color, the event text keeps the rest */
	void setPathLabel(const std::string &marker, const std::string &label);
	void clearPathLabels();
		/* a short label on the rows of given services, drawn like the path label and in its place (
		   "DVB-I" on a satellite channel that also has its internet variant, the state of a DVB-I channel tried from
		   home); an empty label removes it. Given from Python (Components/ServiceList.py) for the services of the list */
	void setRefLabel(const eServiceReference &ref, const std::string &label);
	void clearRefLabels();
		/* the number of given services in the number column, instead of the place of the row: the operator's own
		   channel numbers (23 = TVR 1, with the gaps of the operator), given from Python for the list of a cable
		   network (Components/ServiceList.py, Components/HdsRetele.py). While numbers are set, a row without one has
		   an empty number; clearRefNumbers() brings back the counting of the rows */
	void setRefNumber(const eServiceReference &ref, int number);
	void clearRefNumbers();
		/* Optional per-service picons, from local directories only. Python owns discovery and downloads;
		   paint decodes only visible rows, with a bounded pixmap cache. Missing picons keep the usual row. */
	void addPiconPath(const std::string &path);
	void setPiconResolver(SWIG_PYOBJECT(ePyObject) resolver);
	void setPiconsEnabled(bool enabled);
	void invalidatePicons();
	void invalidatePicons(bool repaint);
	std::string takePiconRequests();
		/* marks at the right end of a DVB service row, when the row has no other label (complex mode): markCrypted, the
		   text `crypted` on a scrambled service (CAIDs known in lamedb or the dxIsScrambledPMT flag of the scan), and
		   markSource, where the service comes from by its in-memory channel transport (satellite, cable, terrestrial).
		   An absent/unknown transport has no source label; ATSC antenna/cable use the corresponding existing labels. The texts
		   are given translated from Python (Components/ServiceList.py, config.usage.hds_semne_lista); 0 = no marks */
		/* HDSatelit 0.7.5 (LCS): markCaSystem = the name of the conditional access system (Viaccess, Nagravision, ...,
		   from the CAIDs in lamedb) instead of `crypted`, when known; markServiceType = SD, HD, UHD, Radio or Data by the
		   service type of a playable DVB reference, texts given translated with setServiceTypeLabels (config.usage.hds_lista_*).
		   HEVC type 0x1F alone does not determine HD/UHD, so its resolution label stays empty. */
	/* markSourceIcon replaces a visible source label with an own procedural symbol. */
	enum { markCrypted = 1, markSource = 2, markCaSystem = 4, markServiceType = 8, markSourceIcon = 16 };
	/* Shared in-memory transport classification: 0 unknown, 1 satellite, 2 cable, 3 terrestrial. */
	static int serviceSource(const eServiceReference &ref);
	void setServiceMarks(int marks, const std::string &crypted, const std::string &satellite, const std::string &cable,
		const std::string &terrestrial);
	void setServiceTypeLabels(const std::string &sd, const std::string &hd, const std::string &uhd,
		const std::string &radio, const std::string &data);
		/* HDSatelit 0.7.5 (LCS): the event progress written as a percent ("45%") in the place of the bar; the size of
		   the picons in percent of their usual place (70..160); the column where the event begins on every row (0 =
		   right after the name, as before) */
	void setProgressPercent(bool percent);
	void setEventTitleColor(int rgb);
	void setNameCentered(bool centered);
	void setPiconScale(int percent);
	void setInfoColumn(int x);
		/* the width of the name column from the start of the name (other images; -1 or 0 = no column) */
	void setColumnWidth(int value);
		/* HDSatelit 0.7.4: the row drawn from the serviceList template of the skin (themes written for the OE-Alliance
		   standard, when the theme's settings choose a style: Components/HdsServiceListSablon.py). For every row that is
		   painted, func(service, flags, number) gives the row as a MultiContent entry ([None, tuple, ...], the tuples of
		   eListboxPythonMultiContent); navigation, marks, numbering, editing and everything else stay those of this list.
		   flags: the row* values below. None = the classic row again. */
	enum { rowSelected = 1, rowMarked = 2, rowMarker = 4, rowNumberedMarker = 8, rowPlayable = 16, rowFolder = 32,
		rowRecorded = 64, rowStreamed = 128, rowNotAvailable = 256 };
	void setEventTitleFunc(SWIG_PYOBJECT(ePyObject) func);
	void setTemplateBuildFunc(SWIG_PYOBJECT(ePyObject) func);
	void setTemplateFont(int index, gFont *font);
protected:
	void cursorHome();
	void cursorEnd();
	int cursorMove(int count=1);
	int cursorValid();
	int cursorSet(int n);
	int cursorGet();

	void cursorSave();
	void cursorRestore();
	int size();
	
	// void setOutputDevice ? (for allocating colors, ...) .. requires some work, though
	void setSize(const eSize &size);
	
		/* the following functions always refer to the selected item */
	void paint(gPainter &painter, eWindowStyle &style, const ePoint &offset, int selected);
	
	int m_visual_mode;
		/* for complex mode */
	eRect m_element_position[celElements];
	ePtr<gFont> m_element_font[celElements];
	ePtr<gPixmap> m_pixmaps[picElements];
	gRGB m_color[colorElements];
	bool m_color_set[colorElements];
	int m_progressbar_height, m_progressbar_border_width;
private:
	typedef std::list<eServiceReference> list;
	
	list m_list;
	/* A manual fill is private until FillFinished; another setRoot cancels it. */
	list m_fill_list;
	list::iterator m_fill_cursor;
	bool m_filling;
	eServiceReference m_fill_root;
	std::map<const eServiceReference*, int> m_fill_hidden;
	list::iterator m_cursor, m_saved_cursor;
	
	int m_cursor_number, m_saved_cursor_number;
	int m_size;
	
	eSize m_itemsize;
	ePtr<iServiceHandler> m_service_center;
	ePtr<iListableService> m_lst;
	
	eServiceReference m_root;

		/* support for marked services */
	std::set<eServiceReference> m_marked;
	std::set<eServiceReference>::const_iterator m_marked_iterator;

		/* services being recorded now (addRecorded) */
	std::set<eServiceReference> m_recorded;
		/* services streamed to the network now (addStreamed) and the text of their mark */
	std::set<eServiceReference> m_streamed;
	std::string m_streamed_label;

		/* support for movemode */
	bool m_current_marked;

	int m_numberoffset;

		/* setHideNumberMarker; for the rows after left out numbered markers: how many were left out before the row (the key
		   is the address of the row in m_list, which a std::list keeps until the row is erased) */
	bool m_hide_number_marker;
	std::map<const eServiceReference*, int> m_hidden_numbered;
	int hiddenNumberedBefore(list::iterator row);

	eServiceReference m_is_playable_ignore;

	int m_itemheight;
	int m_items_distance = 8;
	int m_nonplayable_margin = 0;
	bool m_fallback_enabled = false;

	std::vector<std::pair<std::string, std::string> > m_path_labels;
	std::string pathLabel(const eServiceReference &ref) const;
	std::map<eServiceReference, std::string> m_ref_labels;
	std::map<eServiceReference, int> m_ref_numbers;
	int m_service_marks;
	std::string m_mark_crypted, m_mark_satellite, m_mark_cable, m_mark_terrestrial;
	std::string m_type_sd, m_type_hd, m_type_uhd, m_type_radio, m_type_data;
	bool m_progress_percent;
	bool m_name_centered;
	int m_picon_scale, m_info_column, m_column_width;
	int m_event_title_color = -1; // Inherit the skin's normal and selected colours.
	std::string serviceTypeLabel(const eServiceReference &ref) const;
	std::string serviceMarks(const eServiceReference &ref) const;
	bool m_picons_enabled;
	std::vector<std::string> m_picon_paths;
	std::map<std::string, std::pair<ePtr<gPixmap>, unsigned long> > m_picon_cache;
	unsigned long m_picon_clock;
	std::set<std::string> m_picon_requests;
	ePyObject m_picon_resolver;
	ePyObject m_event_title_func;
	ePyObject m_template_build;
	ePtr<eListboxPythonMultiContent> m_template_row;
	std::string numberText();
	bool paintTemplateRow(gPainter &painter, eWindowStyle &style, const ePoint &offset, int selected, int marked);
	ePtr<gPixmap> servicePicon(const eServiceReference &ref, const std::string &name);
};

#endif
