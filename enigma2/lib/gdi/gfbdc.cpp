#include <lib/gdi/gfbdc.h>

#include <lib/base/init.h>
#include <lib/base/init_num.h>

#include <lib/gdi/accel.h>

#include <stdio.h>
#include <time.h>

gFBDC::gFBDC()
{
	fb=new fbClass;

	if (!fb->Available())
		eFatal("no framebuffer available");

	surface.clut.data = 0;
	/* HD Satelit (VDL1112B): pe HiSilicon trecerea 720x576 -> 1920x1080 (la incarcarea skinului, ~19 s dupa pornire,
	 * sub incarcare) reconfigureaza compozitorul OSD cat video-ul ruleaza: candidat pentru imaginea video mutata
	 * 1-2 cadre. Daca exista rezolutia de la ultima rulare, interfata porneste direct pe ea; altfel 720x576 ca inainte. */
	int pornire_x = 720, pornire_y = 576;
	{
		FILE *f = fopen("/etc/enigma2/hds-fb-ultima-rezolutie", "r");
		if (f)
		{
			int x = 0, y = 0;
			if (fscanf(f, "%d %d", &x, &y) == 2 && x >= 720 && x <= 1920 && y >= 576 && y <= 1080)
			{
				pornire_x = x;
				pornire_y = y;
			}
			fclose(f);
		}
	}
	setResolution(pornire_x, pornire_y); // default res

	reloadSettings();
}

gFBDC::~gFBDC()
{
	delete fb;
	delete[] surface.clut.data;
}

void gFBDC::calcRamp()
{
#if 0
	float fgamma=gamma ? gamma : 1;
	fgamma/=10.0;
	fgamma=1/log(fgamma);
	for (int i=0; i<256; i++)
	{
		float raw=i/255.0; // IIH, float.
		float corr=pow(raw, fgamma) * 256.0;

		int d=corr * (float)(256-brightness) / 256 + brightness;
		if (d < 0)
			d=0;
		if (d > 255)
			d=255;
		ramp[i]=d;

		rampalpha[i]=i*alpha/256;
	}
#endif
	for (int i=0; i<256; i++)
	{
		int d;
		d=i;
		d=(d-128)*(gamma+64)/(128+64)+128;
		d+=brightness-128; // brightness correction
		if (d<0)
			d=0;
		if (d>255)
			d=255;
		ramp[i]=d;

		rampalpha[i]=i*alpha/256;
	}

	rampalpha[255]=255; // transparent BLEIBT bitte so.
}

void gFBDC::setPalette()
{
	if (!surface.clut.data)
		return;

	for (int i=0; i<256; ++i)
	{
		fb->CMAP()->red[i]=ramp[surface.clut.data[i].r]<<8;
		fb->CMAP()->green[i]=ramp[surface.clut.data[i].g]<<8;
		fb->CMAP()->blue[i]=ramp[surface.clut.data[i].b]<<8;
		fb->CMAP()->transp[i]=rampalpha[surface.clut.data[i].a]<<8;
	}
	fb->PutCMAP();
}

void gFBDC::exec(const gOpcode *o)
{
	switch (o->opcode)
	{
	case gOpcode::setPalette:
	{
		gDC::exec(o);
		setPalette();
		break;
	}
	case gOpcode::flip:
	{
		if (m_enable_double_buffering)
		{
			gSurface s(surface);
			surface = surface_back;
			surface_back = s;

			fb->setOffset(surface_back.offset);
		}
		break;
	}
	case gOpcode::waitVSync:
	{
		static timeval l;
		static int t;
		timeval now;

		if (t == 1000)
		{
			gettimeofday(&now, 0);

			int diff = (now.tv_sec - l.tv_sec) * 1000 + (now.tv_usec - l.tv_usec) / 1000;
			eDebug("%d ms latency (%d fps)", diff, t * 1000 / (diff ? diff : 1));
			l = now;
			t = 0;
		}

		++t;

		fb->blit();
		fb->waitVSync();
		break;
	}
	case gOpcode::flush:
		fb->blit();
		break;
	default:
		gDC::exec(o);
		break;
	}
}

void gFBDC::setAlpha(int a)
{
	alpha=a;

	calcRamp();
	setPalette();
}

void gFBDC::setBrightness(int b)
{
	brightness=b;

	calcRamp();
	setPalette();
}

void gFBDC::setGamma(int g)
{
	gamma=g;

	calcRamp();
	setPalette();
}

void gFBDC::setResolution(int xres, int yres)
{
	if ((m_xres == xres) && (m_yres == yres))
		return;

	if (fb->SetMode(xres, yres, 32) < 0)
	{
		// HD Satelit: driverul a refuzat marimea ceruta de tema (hi_fb pe HiSilicon nu trece de 1920x1080; Fury-FHD
		// pe 2K, forum 948). Suprafata se face pe modul ramas pe placa, nu pe cel cerut (stride-ul ar fi fost al
		// latimii vechi: randuri suprapuse). skin.py vede refuzul prin gMainDC.resolutionX()/resolutionY().
		xres = fb->getXRes();
		yres = fb->getYRes();
		if (fb->getBpp() != 32 || fb->Stride() < (unsigned long long)xres * 4)
			eFatal("[gFBDC] framebuffer format rejected: bpp=%u stride=%u", fb->getBpp(), fb->Stride());
		if (xres <= 0 || yres <= 0 || ((m_xres == xres) && (m_yres == yres) && m_pixmap))
			return;
	}

	// The board may accept an ioctl while adjusting just one dimension.
	if (fb->getBpp() != 32 || fb->Stride() < (unsigned long long)xres * 4)
		eFatal("[gFBDC] formatul framebufferului nu permite randuri ARGB32: %dx%d stride=%u bpp=%u",
			xres, yres, fb->Stride(), fb->getBpp());
	m_xres = xres; m_yres = yres;

	for (int y=0; y<m_yres; y++)	// make whole screen transparent
		memset(fb->lfb+y*fb->Stride(), 0x00, fb->Stride());

	surface.type = 0;
	surface.x = m_xres;
	surface.y = m_yres;
	surface.bpp = 32;
	surface.bypp = 4;
	surface.stride = fb->Stride();
	surface.data = fb->lfb;
	surface.offset = 0;

	surface.data_phys = fb->getPhysAddr();

	int fb_size = surface.stride * surface.y;

	if (fb->getNumPages() > 1)
	{
		m_enable_double_buffering = 1;
		surface_back.type = 0;
		surface_back.x = m_xres;
		surface_back.y = m_yres;
		surface_back.bpp = 32;
		surface_back.bypp = 4;
		surface_back.stride = fb->Stride();
		surface_back.offset = surface.y;
		surface_back.data = fb->lfb + fb_size;
		surface_back.data_phys = surface.data_phys + fb_size;

		fb_size *= 2;
	} else
		m_enable_double_buffering = 0;

	eDebug("%dkB available for acceleration surfaces.", (fb->Available() - fb_size)/1024);
	eDebug("resolution: %d x %d x %d (stride: %d)", surface.x, surface.y, surface.bpp, fb->Stride());
	// HD Satelit (R2K 0.7.5): un rand pentru rapoartele testerilor (2K pe HiSilicon cere hi_fb.ko peticit si memorie video):
	// marimea interfetei, paginile, memoria video a placii si cat ramane pentru accelerare
	eDebug("[gFBDC] interfata %dx%d: %d pagini, memoria video %d kB, accelerare %d kB", surface.x, surface.y,
		m_enable_double_buffering ? 2 : 1, fb->Available() / 1024, (fb->Available() - fb_size) / 1024);

	// HD Satelit (ION1): on Dreambox with the ION option the 2D engine has its own buffer (fb.cpp), handed over
	// once, or no memory at all when ION failed; the screen memory is then never used for it. Everywhere else (and
	// with the option off): the memory after the pages, as before.
	void *ion_addr = 0;
	int ion_phys = 0, ion_size = 0;
	const int ion = fb->accelIon(ion_addr, ion_phys, ion_size);
	if (ion == 1)
	{
		eDebug("[gFBDC] accelerare din ION: %d kB", ion_size / 1024);
		if (gAccel::getInstance())
			gAccel::getInstance()->setAccelMemorySpace(ion_addr, ion_phys, ion_size);
	}
	else if (ion == 0 && gAccel::getInstance())
		gAccel::getInstance()->setAccelMemorySpace(fb->lfb + fb_size, surface.data_phys + fb_size, fb->Available() - fb_size);

	if (!surface.clut.data)
	{
		surface.clut.colors = 256;
		surface.clut.data = new gRGB[surface.clut.colors];
	}

	surface_back.clut = surface.clut;

	m_pixmap = new gPixmap(&surface);

	/* HD Satelit (VDL1112B): tine minte rezolutia de lucru (peste 720x576) pentru urmatoarea pornire; se scrie numai la schimbare */
	if (m_xres > 720 || m_yres > 576)
	{
		int x = 0, y = 0;
		FILE *f = fopen("/etc/enigma2/hds-fb-ultima-rezolutie", "r");
		if (f)
		{
			if (fscanf(f, "%d %d", &x, &y) != 2)
				x = y = 0;
			fclose(f);
		}
		if (x != m_xres || y != m_yres)
		{
			f = fopen("/etc/enigma2/hds-fb-ultima-rezolutie", "w");
			if (f)
			{
				fprintf(f, "%d %d\n", m_xres, m_yres);
				fclose(f);
			}
		}
	}
}

void gFBDC::saveSettings()
{
}

void gFBDC::reloadSettings()
{
	alpha=255;
	gamma=128;
	brightness=128;

	calcRamp();
	setPalette();
}

eAutoInitPtr<gFBDC> init_gFBDC(eAutoInitNumbers::graphic-1, "GFBDC");
