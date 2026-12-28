// Boundary cases that would otherwise require thousands of full VM frames.
#define main guest_main
#include "../linux/mobile.c"
#undef main
#include <assert.h>

int main(void)
{
    release = "Test guest";
    select_note(count++);
    for (int i = 0; i < LIMIT+1; i++) edit('W');
    assert(cursor == LIMIT && notes[0].len == LIMIT && !notes[0].body[LIMIT]);
    for (int i = 0; i < 2; i++) {
        large = i;
        render();
        assert(first > 0);
        while (first) {
            int old = first;
            tap(396, 710);
            render();
            assert(first == (old >= rows ? old-rows+1 : 0));
        }
        tap(28, 200);
        assert(!cursor);
        edit(LEFT);
        edit(8);
        assert(cursor == 0 && notes[0].len == LIMIT);
        edit(RIGHT);
        edit(8);
        edit('W');
        assert(cursor == 1 && notes[0].len == LIMIT);
        cursor = LIMIT;
    }
    for (int i = 0; i < LIMIT; i++) edit(8);
    assert(!notes[0].len);
    for (int i = 0; i < LIMIT; i++) edit(10);
    render();
    assert(pos[LIMIT].row == LIMIT);
    for (int i = 0; i < 250; i++) {
        render();
        tap(rand()%W, rand()%H);
        assert(count <= SLOTS && count >= 0);
        if (screen == EDIT) assert(cursor >= 0 && cursor <= notes[active].len);
    }
    puts("PASS length bound, wrapping, navigation, insertion, 1024 line breaks and random taps");
}
