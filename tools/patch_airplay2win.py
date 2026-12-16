#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
给 fingergit/airplay2-win 的示例程序补上「全屏 / 最大化 / 等比缩放」。

原程序的问题：
  1. initVideo() 直接把窗口大小设成视频分辨率，没有任何全屏入口；
  2. 画面上屏时把 m_rect 写死成 (0,0,视频宽,视频高)，窗口被拉伸也不等比缩放，
     所以没法「铺满屏幕且不变形」。

本补丁做的事：
  - 新增 FitRect()：按窗口尺寸等比缩放并居中（letterbox）；
  - 新增 resetOverlay()：窗口尺寸变化后重建 YUV overlay；
  - 新增 f 键：SDL_WM_ToggleFullScreen 切换全屏，失败时回退重建；
  - 新增 m 键：窗口最大化到工作区；
  - 处理 SDL_VIDEORESIZE：拖拽窗口边框即时等比缩放；
  - 启动时若视频分辨率大于桌面，自动缩到桌面可容纳的大小。

用法：python3 patch_airplay2win.py <源码根目录>
"""
import os
import sys

H_PATH = os.path.join("airplay-dll-demo", "CSDLPlayer.h")
C_PATH = os.path.join("airplay-dll-demo", "CSDLPlayer.cpp")
M_PATH = os.path.join("airplay-dll-demo", "airplay-dll-demo.cpp")


def patch(path, pairs):
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig").replace("\r\n", "\n")
    for old, new in pairs:
        if old not in text:
            raise SystemExit("补丁锚点未找到，源码可能已变更: %s\n---\n%s" % (path, old[:120]))
        text = text.replace(old, new, 1)
    out = (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8")
    open(path, "wb").write(out)
    print("patched", path)


H_PAIRS = [
    (
        "\tvoid initVideo(int width, int height);",
        "\tvoid initVideo(int width, int height);\n"
        "\tvoid resetOverlay();\n"
        "\tvoid toggleFullscreen();\n"
        "\tvoid maximizeWindow();",
    ),
    (
        "\tCAirServer m_server;\n\tfloat m_fRatio;",
        "\tCAirServer m_server;\n\tfloat m_fRatio;\n\tint m_vidW;\n\tint m_vidH;\n\tbool m_bFullscreen;",
    ),
]

C_PAIRS = [
    (
        "\t, m_fRatio(1.0f)",
        "\t, m_fRatio(1.0f)\n\t, m_vidW(0)\n\t, m_vidH(0)\n\t, m_bFullscreen(false)",
    ),
    (
        """	// 0x115
	m_surface = SDL_SetVideoMode(width, height, 0, SDL_SWSURFACE);
	SDL_WM_SetCaption("AirPlay Demo [s - start server, q - stop server]", NULL);

	{
		CAutoLock oLock(m_mutexVideo, "initVideo");
		m_yuv = SDL_CreateYUVOverlay(width, height, SDL_IYUV_OVERLAY, m_surface);

		memset(m_yuv->pixels[0], 0, m_yuv->pitches[0] * m_yuv->h);
		memset(m_yuv->pixels[1], 128, m_yuv->pitches[1] * m_yuv->h >> 1);
		memset(m_yuv->pixels[2], 128, m_yuv->pitches[2] * m_yuv->h >> 1);
		m_rect.x = 0;
		m_rect.y = 0;
		m_rect.w = width;
		m_rect.h = height;

		SDL_DisplayYUVOverlay(m_yuv, &m_rect);
	}
}""",
        """	m_vidW = width;
	m_vidH = height;

	int winW = width;
	int winH = height;
	if (!m_bFullscreen) {
		RECT rcWork;
		if (SystemParametersInfo(SPI_GETWORKAREA, 0, &rcWork, 0)) {
			int maxW = rcWork.right - rcWork.left - 60;
			int maxH = rcWork.bottom - rcWork.top - 90;
			if (maxW > 0 && maxH > 0) {
				double s = (double)maxW / (double)width;
				double sy = (double)maxH / (double)height;
				if (sy < s) {
					s = sy;
				}
				if (s < 1.0) {
					winW = (int)(width * s);
					winH = (int)(height * s);
				}
			}
		}
	}

	Uint32 flags = SDL_SWSURFACE | SDL_RESIZABLE;
	if (m_bFullscreen) {
		flags |= SDL_FULLSCREEN;
	}
	m_surface = SDL_SetVideoMode(winW, winH, 0, flags);
	SDL_WM_SetCaption("AirPlay Demo [s start / q stop / f fullscreen / m maximize]", NULL);

	CAutoLock oLock(m_mutexVideo, "initVideo");
	resetOverlay();
}

void CSDLPlayer::toggleFullscreen()
{
	if (NULL == m_surface) {
		return;
	}
	if (SDL_WM_ToggleFullScreen(m_surface) == 0) {
		m_bFullscreen = !m_bFullscreen;
		int w = (m_vidW > 0) ? m_vidW : 600;
		int h = (m_vidH > 0) ? m_vidH : 400;
		initVideo(w, h);
		return;
	}
	m_bFullscreen = !m_bFullscreen;
	CAutoLock oLock(m_mutexVideo, "toggleFullscreen");
	if (m_yuv != NULL) {
		FitRect(&m_rect, m_vidW, m_vidH, m_surface->w, m_surface->h);
		SDL_DisplayYUVOverlay(m_yuv, &m_rect);
	}
}

void CSDLPlayer::maximizeWindow()
{
	if (NULL == m_surface) {
		return;
	}
	RECT rcWork;
	if (!SystemParametersInfo(SPI_GETWORKAREA, 0, &rcWork, 0)) {
		return;
	}
	int w = rcWork.right - rcWork.left;
	int h = rcWork.bottom - rcWork.top;
	if (w <= 0 || h <= 0) {
		return;
	}
	m_bFullscreen = false;
	SDL_Surface* s = SDL_SetVideoMode(w, h, 0, SDL_SWSURFACE | SDL_RESIZABLE);
	if (s == NULL) {
		return;
	}
	m_surface = s;
	CAutoLock oLock(m_mutexVideo, "maximizeWindow");
	resetOverlay();
}""",
    ),
    (
        '/* This function may run in a separate event thread */',
        """static void FitRect(SDL_Rect* pRect, int vidW, int vidH, int winW, int winH)
{
	if (vidW <= 0 || vidH <= 0 || winW <= 0 || winH <= 0) {
		pRect->x = 0;
		pRect->y = 0;
		pRect->w = 0;
		pRect->h = 0;
		return;
	}
	double sx = (double)winW / (double)vidW;
	double sy = (double)winH / (double)vidH;
	double s = (sx < sy) ? sx : sy;
	pRect->w = (int)(vidW * s + 0.5);
	pRect->h = (int)(vidH * s + 0.5);
	if (pRect->w > winW) {
		pRect->w = winW;
	}
	if (pRect->h > winH) {
		pRect->h = winH;
	}
	pRect->x = (winW - pRect->w) / 2;
	pRect->y = (winH - pRect->h) / 2;
}

void CSDLPlayer::resetOverlay()
{
	if (NULL != m_yuv) {
		SDL_FreeYUVOverlay(m_yuv);
		m_yuv = NULL;
	}
	if (m_surface != NULL && m_vidW > 0 && m_vidH > 0) {
		m_yuv = SDL_CreateYUVOverlay(m_vidW, m_vidH, SDL_IYUV_OVERLAY, m_surface);
		if (m_yuv != NULL) {
			memset(m_yuv->pixels[0], 0, m_yuv->pitches[0] * m_yuv->h);
			memset(m_yuv->pixels[1], 128, (m_yuv->pitches[1] * m_yuv->h) >> 1);
			memset(m_yuv->pixels[2], 128, (m_yuv->pitches[2] * m_yuv->h) >> 1);
			FitRect(&m_rect, m_vidW, m_vidH, m_surface->w, m_surface->h);
			SDL_DisplayYUVOverlay(m_yuv, &m_rect);
		}
	}
}

/* This function may run in a separate event thread */""",
    ),
    (
        "\tif (data->width != m_rect.w || data->height != m_rect.h) {",
        "\tif (data->width != m_vidW || data->height != m_vidH) {",
    ),
    (
        """	m_rect.x = 0;
	m_rect.y = 0;
	m_rect.w = data->width;
	m_rect.h = data->height;

	SDL_DisplayYUVOverlay(m_yuv, &m_rect);""",
        """	if (m_surface != NULL) {
		FitRect(&m_rect, data->width, data->height, m_surface->w, m_surface->h);
	}
	else {
		m_rect.x = 0;
		m_rect.y = 0;
		m_rect.w = data->width;
		m_rect.h = data->height;
	}

	SDL_DisplayYUVOverlay(m_yuv, &m_rect);""",
    ),
    (
        "\t\tcase SDL_VIDEOEXPOSE: {",
        """		case SDL_VIDEORESIZE: {
			SDL_Surface* s = SDL_SetVideoMode(event.resize.w, event.resize.h, 0, SDL_SWSURFACE | SDL_RESIZABLE);
			if (s != NULL) {
				m_surface = s;
				CAutoLock oLock(m_mutexVideo, "SDL_VIDEORESIZE");
				resetOverlay();
			}
			break;
		}
		case SDL_VIDEOEXPOSE: {""",
    ),
    (
        "\t\t\t\tcase SDLK_MINUS: {",
        """				case SDLK_f: {
					toggleFullscreen();
					break;
				}
				case SDLK_m: {
					maximizeWindow();
					break;
				}
				case SDLK_MINUS: {""",
    ),
]

M_PAIRS = [
    (
        r'printf("Usage: \n [s] to start server\n [q] to stop\n [-] and [=] to scale video size.\n\n");',
        r'printf("Usage: \n [s] to start server\n [q] to stop\n [f] fullscreen\n [m] maximize\n [-] and [=] to scale video size.\n\n");',
    ),
]


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    patch(os.path.join(root, H_PATH), H_PAIRS)
    patch(os.path.join(root, C_PATH), C_PAIRS)
    patch(os.path.join(root, M_PATH), M_PAIRS)
    print("done")


if __name__ == "__main__":
    main()
