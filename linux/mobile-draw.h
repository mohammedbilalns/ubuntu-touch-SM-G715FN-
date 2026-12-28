// Small RGB surface and baseline-aligned text, shared by all VM screens.
#include <math.h>
#include <stdint.h>

enum { W = 540, H = 1170 };
enum { SMALL, LABEL, BODY, BOLD, LARGE, TITLE, HEAD, CLOCK };
struct glyph { int offset, x, y, w, h, advance; };
#include "fonts.inc"

typedef unsigned color;
static unsigned char framebuffer[H][W][3], wallpaper[H][W][3];
static const color ink = 0xf4f7f3, dim = 0xb2c3bf, mint = 0x94efb4, bg = 0x11191c;
static const color line = 0x374648, key = 0x39484d, dark = 0x223034, coral = 0xffad99;

static int blend(int a, int b, int t)
{
    return (a * (255 - t) + b * t + 127) / 255;
}

static void pixel(int x, int y, color c, int alpha)
{
    if ((unsigned)x >= W || (unsigned)y >= H) return;
    unsigned char *p = framebuffer[y][x];
    for (int i = 0; i < 3; i++)
        p[i] = blend(p[i], (c >> (16 - 8*i)) & 255, alpha);
}

static void rect(int x, int y, int w, int h, int radius, color c)
{
    for (int j = 0; j < h; j++) {
        int dy = radius - (j < h/2 ? j : h-1-j);
        int skip = dy > 0 ? radius - (int)round(sqrt(radius*radius - (dy-0.5)*(dy-0.5))) : 0;
        for (int i = skip; i < w - skip; i++)
            pixel(x+i, y+j, c, 255);
    }
}

static void stroke(int x, int y, int u, int v, int width, color c)
{
    int n = abs(u-x) + abs(v-y) + 1;
    for (int i = 0; i <= n; i++)
        rect(x+(u-x)*i/n-width/2, y+(v-y)*i/n-width/2, width, width, width/2, c);
}

static int glyph_index(char ch)
{
    unsigned char c = (unsigned char)ch;
    return c >= 32 && c < 127 ? c - 32 : '?' - 32;
}

static int advance(int font, char ch)
{
    return fonts[font][glyph_index(ch)].advance;
}

static int measure(int font, const char *s)
{
    int width = 0;
    for (; *s; s++) width += advance(font, *s);
    return width;
}

static void text(int x, int baseline, int font, color c, const char *s)
{
    for (; *s; s++) {
        const struct glyph *g = &fonts[font][glyph_index(*s)];
        for (int y = 0; y < g->h; y++)
            for (int i = 0; i < g->w; i++)
                pixel(x+g->x+i, baseline+g->y+y, c, coverage[g->offset+y*g->w+i]);
        x += g->advance;
    }
}

static void center(int x, int y, int font, color c, const char *s)
{
    text(x-measure(font, s)/2, y, font, c, s);
}

static void right(int x, int y, int font, color c, const char *s)
{
    text(x-measure(font, s), y, font, c, s);
}

static color mix(color a, color b, int t)
{
    color result = 0;
    for (int i = 0; i < 24; i += 8)
        result |= (color)blend((a >> i) & 255, (b >> i) & 255, t) << i;
    return result;
}

// Cache a dawn landscape once. Each ridge has its own slope and detail.
static void dawn(void)
{
    static const color ridges[] = {0xbd7770, 0x875c65, 0x4d4759, 0x273a46, 0x142932, 0x0a1c23};
    unsigned seed = 121;
    for (int x = 0; x < W; x++) {
        int top[6];
        for (int i = 0; i < 6; i++) {
            double t = x + i*161;
            top[i] = 520 + i*64 + (i%2 ? -1 : 1)*(x-270)/5
                   + 36*sin(t/84) + 15*sin(t/31) + 6*sin(t/9) + 3*sin(t/3);
        }
        for (int y = 0; y < H; y++) {
            color c = y < 345 ? mix(0x0d2230, 0x486574, y*255/345)
                    : mix(0x486574, 0xffb181, y < 557 ? (y-345)*255/212 : 255);
            int d = (x-364)*(x-364)+(y-496)*(y-496);
            if (d < 220*220) c = mix(c, 0xffab72, (220*220-d)/520);
            if (d < 71*71) c = 0xffdfaa;
            for (int i = 0; i < 6; i++)
                if (y >= top[i]) c = ridges[i];
            seed = 1664525*seed + 1013904223;
            if (y < 310 && seed % 3101 == 0) c = 0xcee2de;
            pixel(x, y, c, 255);
            pixel(x, y, seed & 1 ? 0 : 0xffffff, (seed >> 28)/2);
        }
    }
    memcpy(wallpaper, framebuffer, sizeof wallpaper);
}
