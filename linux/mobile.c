// Touch interface running entirely inside the ARM64 guest. No file-backed notes.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysinfo.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>
#include "mobile-draw.h"

enum screen { HOME, NOTES, EDIT, DELETE_NOTE, SETTINGS, SYSTEM };
enum action { OPEN = 128, BACK, NEW, PICK, ERASE, CANCEL, CONFIRM, SHIFT, SYMBOLS,
              SIZE, CLOCK_STYLE, MOVE_CURSOR, UP, DOWN, LEFT, RIGHT };
enum { LIMIT = 1024, SLOTS = 6, MARGIN = 28 };
struct note { char body[LIMIT+1]; int len; };
static struct note notes[SLOTS];
static int count, active, cursor, shift, symbols, large, twelve;
static int pressed;
static enum screen screen;
static const char *release;
static struct point { int x, row; } pos[LIMIT+1];
static int first, rows, spacing;
static struct target { int x, y, w, h, action, arg; } targets[64];
static int n_targets;

static void target(int x, int y, int w, int h, int action, int arg)
{
    if (n_targets == 64) abort();
    targets[n_targets++] = (struct target){x, y, w, h, action, arg};
}

static void back(int y, const char *label, int action)
{
    stroke(42, y-12, 30, y, 4, mint);
    stroke(30, y, 42, y+12, 4, mint);
    text(58, y+8, LABEL, mint, label);
    target(0, y-36, 170, 72, action, 0);
}

static void button(int x, int y, int w, const char *s, color c, int action)
{
    rect(x, y, w, 68, 18, c);
    center(x+w/2, y+42, LABEL, bg, s);
    target(x, y, w, 68, action, 0);
}

#ifdef MOBILE_FBDEV
static int read_sysfs_str(const char *path, char *out, size_t cap)
{
    FILE *f = fopen(path, "r");
    if (!f)
        return 0;
    size_t n = fread(out, 1, cap - 1, f);
    fclose(f);
    while (n > 0 && (out[n - 1] == '\n' || out[n - 1] == '\r' || out[n - 1] == ' '))
        --n;
    out[n] = '\0';
    return n > 0;
}

static void battery_summary(char *buf, size_t cap, int verbose)
{
    char pct[16], status[32];
    int has_pct = read_sysfs_str("/sys/class/power_supply/battery/capacity", pct, sizeof pct);
    int has_st = read_sysfs_str("/sys/class/power_supply/battery/status", status, sizeof status);
    if (!has_pct) {
        snprintf(buf, cap, "%s", verbose ? "Unavailable" : "Ubuntu");
        return;
    }
    int charging = has_st && strcmp(status, "Charging") == 0;
    if (verbose)
        snprintf(buf, cap, "%s%% (%s)", pct, has_st ? status : "Unknown");
    else
        snprintf(buf, cap, "%s%%%s", pct, charging ? "+" : "");
}
#endif

static void clock_label(void)
{
    time_t now = time(NULL);
    struct tm *t = gmtime(&now);
    char hour[20], date[48];
    strftime(hour, sizeof hour, twelve ? "%I:%M" : "%H:%M", t);
    strftime(date, sizeof date, "%A, %B %-d", t);
    if (screen == HOME) {
        center(W/2, 207, CLOCK, ink, hour);
        center(W/2, 262, BODY, ink, date);
        center(W/2, 304, SMALL, ink, twelve ? (t->tm_hour < 12 ? "AM  UTC" : "PM  UTC") : "UTC");
    } else {
#ifdef MOBILE_FBDEV
        /* Clear the SM-G715FN top-left punch-hole camera cutout. */
        int status_x = 68;
        char status_right[32];
        battery_summary(status_right, sizeof status_right, 0);
#else
        int status_x = MARGIN;
        const char *status_right = "Ubuntu";
#endif
        text(status_x, 39, LABEL, ink, hour);
        text(status_x + measure(LABEL, hour) + 12, 39, SMALL, dim,
             twelve ? (t->tm_hour < 12 ? "AM UTC" : "PM UTC") : "UTC");
        right(W-MARGIN, 39, SMALL, dim, status_right);
    }
}

static void launcher(void)
{
    static const char *names[] = {"Notes", "Settings", "System"};
    static const color colors[] = {0xffd098, mint, 0xadcfee};
    static const int pages[] = {NOTES, SETTINGS, SYSTEM};
    for (int i = 0; i < 3; i++) {
        int x = 106 + 164*i, y = 945;
        color c = colors[i];
        rect(x-49, y-49, 98, 98, 30, c);
        if (i == 0) {
            rect(x-23, y-29, 46, 58, 7, bg);
            for (int j = 0; j < 3; j++)
                rect(x-14, y-14+12*j, j == 2 ? 17 : 28, 4, 2, c);
        } else if (i == 1) {
            for (int j = -1; j <= 1; j++) {
                int yy = y+18*j, xx = x+(j ? -9 : 10);
                rect(x-26, yy-2, 52, 5, 2, bg);
                rect(xx-8, yy-8, 17, 17, 8, bg);
                rect(xx-3, yy-3, 7, 7, 3, c);
            }
        } else {
            rect(x-29, y-23, 58, 46, 8, bg);
            stroke(x-18, y-9, x-9, y, 4, c);
            stroke(x-9, y, x-18, y+9, 4, c);
            rect(x-3, y+7, 19, 4, 2, c);
        }
        center(x, y+88, LABEL, ink, names[i]);
        target(x-76, y-65, 152, 170, OPEN, pages[i]);
    }
}

static void heading(const char *s)
{
    back(100, "Home", BACK);
    text(MARGIN, 208, HEAD, ink, s);
}

#ifdef MOBILE_FBDEV
#define NOTES_CLEAR_COPY "Rebooting clears all notes."
#define EDITOR_CLEAR_COPY "RAM only, clears on reboot"
#define SETTINGS_CLEAR_COPY "Settings reset on reboot."
#define RUNTIME_COPY "Running on SM-G715FN"
#else
#define NOTES_CLEAR_COPY "Closing the VM clears all notes."
#define EDITOR_CLEAR_COPY "Cleared when the VM closes"
#define SETTINGS_CLEAR_COPY "Settings reset when the VM closes."
#define RUNTIME_COPY "Running in QEMU"
#endif

static void list(void)
{
    heading("Notes");
    text(MARGIN, 258, BODY, dim, NOTES_CLEAR_COPY);
    for (int i = 0; i < count; i++) {
        int y = 310 + 107*i, width = 0, j = 0;
        char line1[128], summary[40];
        const char *s = notes[i].body;
        s += strspn(s, " \n");
        while (s[j] && s[j] != '\n' && width + advance(BOLD, s[j]) <= W-110 && j < 122) {
            width += advance(BOLD, s[j]);
            line1[j] = s[j];
            j++;
        }
        strcpy(line1+j, s[j] && s[j] != '\n' ? "..." : "");
        text(MARGIN, y+34, BOLD, ink, j ? line1 : "Untitled");
        snprintf(summary, sizeof summary, "%d character%s", notes[i].len, notes[i].len == 1 ? "" : "s");
        text(MARGIN, y+70, SMALL, dim, summary);
        rect(MARGIN, y+93, W-2*MARGIN, 1, 0, line);
        target(0, y-8, W, 105, PICK, i);
    }
    if (count < SLOTS) button(MARGIN, 1000, W-2*MARGIN, "New note", mint, NEW);
    else center(W/2, 1045, BODY, dim, "Delete a note to make space.");
}

static void keyboard(void)
{
    const char *letters[] = {"qwertyuiop", "asdfghjkl", "zxcvbnm"};
    const char *marks[] = {"1234567890", "-/:;()$&@", ",?!'\"_="};
    const char *extra[] = {"[]{}#%^*+~", "\\|<>\x60!?-:", ",;@&/()"};
    rect(0, 744, W, H-744, 0, 0x192529);
    for (int row = 0; row < 3; row++) {
        const char *keys = symbols == 2 ? extra[row] : symbols ? marks[row] : letters[row];
        int start = (W-54*(int)strlen(keys))/2, y = 759+88*row;
        for (int i = 0; keys[i]; i++) {
            int x = start+54*i;
            char ch[] = {keys[i], 0};
            if (shift && !symbols) ch[0] -= 'a'-'A';
            int lit = pressed == keys[i];
            rect(x+3, y, 48, 78, 11, lit ? mint : key);
            center(x+27, y+49, LARGE, lit ? bg : ink, ch);
            target(x, y-5, 54, 88, ch[0], 0);
        }
    }
    rect(6, 935, 68, 78, 11, shift && !symbols ? mint : dark);
    center(40, 982, LABEL, shift && !symbols ? bg : ink,
           symbols == 2 ? "123" : symbols ? "#+" : "Aa");
    target(0, 930, 81, 88, SHIFT, 0);
    rect(466, 935, 68, 78, 11, pressed == '\b' ? key : dark);
    stroke(481, 974, 494, 961, 3, ink);
    stroke(481, 974, 494, 987, 3, ink);
    stroke(494, 961, 519, 961, 3, ink);
    stroke(494, 987, 519, 987, 3, ink);
    stroke(519, 961, 519, 987, 3, ink);
    stroke(500, 969, 510, 979, 3, ink);
    stroke(500, 979, 510, 969, 3, ink);
    target(459, 930, 81, 88, '\b', 0);
    const int bounds[] = {0, 110, 177, 414, 540};
    const int actions[] = {SYMBOLS, '.', ' ', '\n'};
    const char *names[] = {symbols ? "ABC" : "123", ".", "space", "return"};
    for (int i = 0; i < 4; i++) {
        int x = bounds[i], w = bounds[i+1]-x;
        int lit = pressed == actions[i];
        rect(x+5, 1023, w-10, 78, 11, lit ? ink : i == 3 ? mint : key);
        center(x+w/2, 1071, LABEL, lit || i == 3 ? bg : ink, names[i]);
        target(x, 1018, w, 88, actions[i], 0);
    }
}

static int note_font(int i, int title_end)
{
    return i < title_end ? (large ? TITLE : BOLD) : (large ? LARGE : BODY);
}

static void editor(void)
{
    const struct note *n = &notes[active];
    back(100, "Notes", BACK);
    if (n->len) {
        center(327, 108, LABEL, coral, "Delete");
        target(267, 64, 120, 72, ERASE, 0);
    }
    center(464, 108, LABEL, mint, "Done");
    target(401, 64, 127, 72, BACK, 0);
    rect(MARGIN, 147, W-2*MARGIN, 1, 0, line);

    // Keep an insertion point for every character, including the end of the note.
    int x = MARGIN, row = 0, title_end = strcspn(n->body, "\n");
    for (int i = 0; i <= n->len; i++) {
        char ch = n->body[i];
        int w = ch && ch != '\n' ? advance(note_font(i, title_end), ch) : 0;
        int needed = w;
        if (i && n->body[i-1] == ' ' && ch != ' ' && ch != '\n') {
            for (int j = i+1; j < n->len && n->body[j] != ' ' && n->body[j] != '\n'; j++)
                needed += advance(note_font(j, title_end), n->body[j]);
        }
        if (x+w > W-MARGIN || (needed <= W-2*MARGIN && x+needed > W-MARGIN)) {
            x = MARGIN;
            row++;
        }
        pos[i] = (struct point){x, row};
        if (ch == '\n') { x = MARGIN; row++; }
        else x += w;
    }
    spacing = large ? 51 : 42;
    rows = 460/spacing + 1;
    if (first+rows > row+1) first = row-rows+1;
    if (pos[cursor].row < first) first = pos[cursor].row;
    if (pos[cursor].row >= first+rows) first = pos[cursor].row-rows+1;
    if (first < 0) first = 0;
    for (int i = 0; i < n->len; i++) {
        int r = pos[i].row-first;
        if (r < 0 || r >= rows || n->body[i] == '\n') continue;
        char s[] = {n->body[i], 0};
        text(pos[i].x, 201+r*spacing, note_font(i, title_end), ink, s);
    }
    if (!n->len) text(MARGIN+6, 201, large ? TITLE : BOLD, dim, "Write a note");
    rect(pos[cursor].x, 201+(pos[cursor].row-first)*spacing-spacing+10, 3, spacing-4, 1, mint);
    target(0, 151, W, 526, MOVE_CURSOR, 0);

    char status[48];
    snprintf(status, sizeof status, "%d / %d", n->len, LIMIT);
    text(MARGIN, 718, SMALL, n->len == LIMIT ? coral : dim, status);
    if (pos[n->len].row >= rows) {
        center(228, 718, SMALL, dim, "RAM only");
        for (int i = 0; i < 2; i++) {
            int xx = 396+i*88, sign = i ? 1 : -1;
            color c = (i ? first+rows <= pos[n->len].row : first > 0) ? mint : line;
            stroke(xx-12, 711-5*sign, xx, 711+6*sign, 4, c);
            stroke(xx+12, 711-5*sign, xx, 711+6*sign, 4, c);
            target(xx-42, 678, 84, 65, i ? DOWN : UP, 0);
        }
    } else right(W-MARGIN, 718, SMALL, dim, EDITOR_CLEAR_COPY);
    keyboard();
}

static void preferences(void)
{
    heading("Settings");
    const char *labels[] = {"Large note text", "12-hour clock"};
    for (int i = 0; i < 2; i++) {
        int y = 319+115*i, on = i ? twelve : large;
        text(MARGIN, y+9, BOLD, ink, labels[i]);
        rect(430, y-23, 82, 46, 23, on ? mint : key);
        rect(435+36*on, y-18, 36, 36, 18, on ? bg : ink);
        target(0, y-50, W, 100, i ? CLOCK_STYLE : SIZE, 0);
        rect(MARGIN, y+56, W-2*MARGIN, 1, 0, line);
    }
    text(MARGIN, 556, large ? LARGE : BODY, dim, "This is how your note will look.");
    text(MARGIN, 1054, SMALL, dim, SETTINGS_CLEAR_COPY);
}

static void system_info(void)
{
    struct utsname u;
    struct sysinfo info;
    heading("System");
    if (uname(&u) || sysinfo(&info)) {
        text(MARGIN, 301, BODY, coral, "System information unavailable.");
        return;
    }
    char ram[32];
    snprintf(ram, sizeof ram, "%llu MiB", (unsigned long long)info.totalram*info.mem_unit >> 20);
    const char *names[] = {"Guest", "Architecture", "Kernel", "Usable memory", "Notes storage"};
    const char *values[] = {release, u.machine, u.release, ram, "RAM only"};
    for (int i = 0; i < 5; i++) {
        int y = 301+i*116;
        text(MARGIN, y, SMALL, dim, names[i]);
        text(MARGIN, y+42, BOLD, ink, values[i]);
        rect(MARGIN, y+74, W-2*MARGIN, 1, 0, line);
    }
#ifdef MOBILE_FBDEV
    char batt[64], hw[64];
    battery_summary(batt, sizeof batt, 1);
    int has_ufs = access("/sys/devices/platform/13520000.ufs", F_OK) == 0;
    int has_wlan = access("/sys/class/net/wlan0", F_OK) == 0;
    snprintf(hw, sizeof hw, "UFS: %s  |  wlan0: %s",
             has_ufs ? "ok" : "absent", has_wlan ? "present" : "absent");
    text(MARGIN, 881, SMALL, dim, "Battery");
    text(MARGIN, 923, BOLD, ink, batt);
    rect(MARGIN, 955, W-2*MARGIN, 1, 0, line);
    text(MARGIN, 995, SMALL, dim, hw);
#endif
    text(MARGIN, 1054, BODY, mint, RUNTIME_COPY);
}

static void render(void)
{
    n_targets = 0;
    if (screen == HOME) memcpy(framebuffer, wallpaper, sizeof framebuffer);
    else rect(0, 0, W, H, 0, bg);
    clock_label();
    switch (screen) {
    case HOME: launcher(); break;
    case NOTES: list(); break;
    case SETTINGS: preferences(); break;
    case SYSTEM: system_info(); break;
    case EDIT: editor(); break;
    case DELETE_NOTE:
        text(MARGIN, 479, HEAD, ink, "Delete note?");
        text(MARGIN, 542, BODY, dim, "This removes the note from RAM.");
        button(MARGIN, 646, 228, "Cancel", mint, CANCEL);
        button(284, 646, 228, "Delete", coral, CONFIRM);
        break;
    }
    if (screen != HOME) {
        rect(190, 1137, 160, 7, 4, ink);
        target(100, 1108, 340, 62, OPEN, HOME);
    }
}

static void select_note(int index)
{
    active = index;
    cursor = notes[index].len;
    shift = symbols = 0;
    screen = EDIT;
}

static void remove_note(void)
{
    count--;
    memmove(notes+active, notes+active+1, (count-active)*sizeof notes[0]);
    memset(&notes[count], 0, sizeof notes[0]);
    screen = NOTES;
}

static void move(int x, int row)
{
    int best = W+1;
    for (int i = 0; i <= notes[active].len; i++) {
        int distance = abs(pos[i].x-x);
        if (pos[i].row == row && distance < best) { best = distance; cursor = i; }
    }
    if (best > W) cursor = notes[active].len;
}

static void edit(int ch)
{
    struct note *n = &notes[active];
    if (ch == LEFT && cursor) cursor--;
    else if (ch == RIGHT && cursor < n->len) cursor++;
    else if (ch == '\b' && cursor) {
        memmove(n->body+cursor-1, n->body+cursor, n->len-cursor+1);
        cursor--;
        n->len--;
    } else if ((ch == '\n' || (ch >= 32 && ch < 127)) && n->len < LIMIT) {
        memmove(n->body+cursor+1, n->body+cursor, n->len-cursor+1);
        n->body[cursor++] = ch;
        n->len++;
        shift = 0;
    }
}

static void tap(int x, int y)
{
    for (int i = 0; i < n_targets; i++) {
        struct target t = targets[i];
        if (x < t.x || x >= t.x+t.w || y < t.y || y >= t.y+t.h) continue;
        switch (t.action) {
        case OPEN:
            if (screen == EDIT && !notes[active].len) remove_note();
            screen = t.arg;
            if (screen == NOTES && !count) select_note(count++);
            break;
        case BACK:
            if (screen == EDIT) {
                if (!notes[active].len) remove_note();
                screen = NOTES;
            } else screen = HOME;
            break;
        case NEW: if (count < SLOTS) select_note(count++); break;
        case PICK: select_note(t.arg); break;
        case ERASE: screen = DELETE_NOTE; break;
        case CANCEL: screen = EDIT; break;
        case CONFIRM: remove_note(); break;
        case SHIFT:
            if (symbols) symbols = 3-symbols;
            else shift = !shift;
            break;
        case SYMBOLS: symbols = !symbols; shift = 0; break;
        case SIZE: large = !large; break;
        case CLOCK_STYLE: twelve = !twelve; break;
        case MOVE_CURSOR: {
            // Pick the nearest line center, including descenders below the baseline.
            int middle = 201 - (large ? 12 : 10);
            int row = (y-middle+spacing/2)/spacing;
            move(x, first+(row < rows ? row : rows-1));
            break;
        }
        // Move a page at a time, retaining one line of context.
        case UP:
            if (first) move(pos[cursor].x, first >= rows ? first-rows+1 : 0);
            break;
        case DOWN:
            if (first+rows <= pos[notes[active].len].row)
                move(pos[cursor].x, first+2*(rows-1));
            break;
        default:
            pressed = t.action;
            if (pressed >= 'A' && pressed <= 'Z') pressed += 'a'-'A';
            edit(t.action);
            break;
        }
        return;
    }
}

#ifdef MOBILE_FBDEV
#include "mobile-fbdev.h"

int main(int argc, char **argv)
{
    release = argc == 2 ? argv[1] : "Ubuntu 22.04.5 LTS";
    dawn();
#ifdef MOBILE_FBDEV_PID1
    return mobile_fbdev_pid1_run(render, framebuffer, tap);
#else
    return mobile_fbdev_run(render, framebuffer, tap, NULL);
#endif
}
#else
// One fixed-size RGB frame per input. Only local UI events cross the port.
int main(int argc, char **argv)
{
    if (argc != 2) return 1;
    release = argv[1];
    dawn();
    char input[48];
    while (1) {
        render();
        if (fwrite(framebuffer, 1, sizeof framebuffer, stdout) != sizeof framebuffer ||
            fflush(stdout) || !fgets(input, sizeof input, stdin)) break;
        int x, y;
        pressed = 0;
        if (sscanf(input, "tap %4d %4d", &x, &y) == 2) tap(x, y);
        else if (screen == EDIT && sscanf(input, "key %3d", &x) == 1) {
            if (x == 1) edit(LEFT);
            else if (x == 2) edit(RIGHT);
            else if (x >= 0 && x < 127) edit(x);
        }
    }
    return 1;
}
#endif
