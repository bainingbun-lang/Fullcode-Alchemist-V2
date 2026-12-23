#pragma once

struct Board {
    int width = 0;
    int height = 0;
    int column = 0;
    int row = 0;
};

bool load_board(Board &board);
void move_cursor(Board &board, int dx, int dy);
