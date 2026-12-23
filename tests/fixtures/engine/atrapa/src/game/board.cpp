#include <cstdio>
#include "board.h"

bool load_board(Board &board) {
    FILE *file = fopen("data\\level.txt", "r");
    if (!file) return false;
    bool loaded = fscanf(file, "%d %d", &board.width, &board.height) == 2;
    fclose(file);
    return loaded && board.width > 0 && board.height > 0;
}

void move_cursor(Board &board, int dx, int dy) {
    if (board.width == 0) return;
    board.column = (board.column + dx + board.width) % board.width;
    board.row = (board.row + dy + board.height) % board.height;
}
