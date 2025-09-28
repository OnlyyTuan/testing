"""
File: brick_crush_game/game.py
Run: python game.py
Dependencies: pygame
Install: pip install pygame

Minimal match-3 game (8x8) with basic special bricks:
 - 3-in-row => clear
 - 4-in-row => spawn row/column clear
 - 5-in-row => spawn color clear (remove all of that color)
 - T/L => spawn bomb clear (3x3)
Basic HUD (score, moves, level). No external assets.
"""

import pygame
import random
import sys
from enum import Enum, auto
from collections import defaultdict

# CONFIG
GRID_ROWS = 8
GRID_COLS = 8
TILE_SIZE = 64
PADDING = 16
TOP_PANEL = 120
WINDOW_WIDTH = GRID_COLS * TILE_SIZE + PADDING * 2
WINDOW_HEIGHT = GRID_ROWS * TILE_SIZE + PADDING * 2 + TOP_PANEL
FPS = 60

# Colors (6 types)
TYPE_COLORS = [
    (239, 83, 80),   # red
    (66, 165, 245),  # blue
    (102, 187, 106), # green
    (255, 238, 88),  # yellow
    (171, 71, 188),  # purple
    (255, 167, 38),  # orange
]

BG_COLOR = (30, 30, 40)
GRID_BG = (50, 50, 60)
HIGHLIGHT = (255, 255, 255)
TEXT_COLOR = (230, 230, 230)

# Scoring
SCORE_FOR_3 = 10
SCORE_FOR_4 = 20
SCORE_FOR_5 = 50
CHAIN_BONUS_MULTIPLIER = 1  # could increase per chain

# Levels: 10 sample levels
LEVELS = [
    {"target": 200, "moves": 30},
    {"target": 400, "moves": 28},
    {"target": 700, "moves": 26},
    {"target": 1100, "moves": 24},
    {"target": 1600, "moves": 22},
    {"target": 2200, "moves": 20},
    {"target": 3000, "moves": 18},
    {"target": 4000, "moves": 16},
    {"target": 5200, "moves": 14},
    {"target": 6600, "moves": 12},
]

# Enums
class SpecialType(Enum):
    NONE = 0
    ROW = auto()
    COLUMN = auto()
    BOMB = auto()       # 3x3
    COLOR = auto()      # clear all of color

class Brick:
    # Holds logical tile data. Rendering handled externally.
    def __init__(self, row, col, brick_type=None, special=SpecialType.NONE):
        self.row = row
        self.col = col
        self.brick_type = brick_type if brick_type is not None else random.randrange(len(TYPE_COLORS))
        self.special = special

    def set_pos(self, row, col):
        self.row = row
        self.col = col

    def copy(self):
        return Brick(self.row, self.col, self.brick_type, self.special)

class Board:
    def __init__(self, rows=GRID_ROWS, cols=GRID_COLS):
        self.rows = rows
        self.cols = cols
        self.grid = [[None for _ in range(cols)] for _ in range(rows)]
        self._fill_initial_board()

    def _fill_initial_board(self):
        # Fill while avoiding immediate matches; if match occurs, retry that cell
        for r in range(self.rows):
            for c in range(self.cols):
                while True:
                    b = Brick(r, c)
                    self.grid[r][c] = b
                    matches = self._matches_at_cell(r, c)
                    if not matches:
                        break
                    # if there's a match involving this newly placed brick, retry randomizing
        # After full fill, optional: resolve existing matches if any remain (rare)
        found = self.find_matches()
        while found:
            self.clear_matches(found)
            self.collapse()
            self.refill()
            found = self.find_matches()

    def random_brick(self, row, col):
        return Brick(row, col)

    def in_bounds(self, r, c):
        return 0 <= r < self.rows and 0 <= c < self.cols

    def swap(self, r1, c1, r2, c2):
        a = self.grid[r1][c1]
        b = self.grid[r2][c2]
        self.grid[r1][c1], self.grid[r2][c2] = b, a
        if a:
            a.set_pos(r2, c2)
        if b:
            b.set_pos(r1, c1)

    def try_swap_and_resolve(self, r1, c1, r2, c2):
        # Only allow adjacent swaps
        if not (abs(r1 - r2) + abs(c1 - c2) == 1):
            return False, 0, 0  # invalid swap
        self.swap(r1, c1, r2, c2)
        matches = self.find_matches()
        if not matches:
            # swap back
            self.swap(r1, c1, r2, c2)
            return False, 0, 0
        # else commit and process chain
        total_score = 0
        chains = 0
        while matches:
            gained = self.clear_matches(matches)
            total_score += gained * (CHAIN_BONUS_MULTIPLIER ** chains)
            self.collapse()
            self.refill()
            chains += 1
            matches = self.find_matches()
        return True, total_score, chains

    def _matches_at_cell(self, r, c):
        # helper to check if placing a brick at r,c creates immediate match (used during init)
        b = self.grid[r][c]
        if not b:
            return []
        t = b.brick_type
        # check horizontal
        coords = [(r, c)]
        # left
        cc = c - 1
        while cc >= 0 and self.grid[r][cc] and self.grid[r][cc].brick_type == t:
            coords.append((r, cc)); cc -= 1
        # right
        cc = c + 1
        while cc < self.cols and self.grid[r][cc] and self.grid[r][cc].brick_type == t:
            coords.append((r, cc)); cc += 1
        if len(coords) >= 3:
            return coords
        # vertical
        coords = [(r, c)]
        rr = r - 1
        while rr >= 0 and self.grid[rr][c] and self.grid[rr][c].brick_type == t:
            coords.append((rr, c)); rr -= 1
        rr = r + 1
        while rr < self.rows and self.grid[rr][c] and self.grid[rr][c].brick_type == t:
            coords.append((rr, c)); rr += 1
        if len(coords) >= 3:
            return coords
        return []

    def find_matches(self):
        # returns dict mapping match_id -> list of (r,c) and meta (length, orientation)
        visited = [[False]*self.cols for _ in range(self.rows)]
        matches = []  # list of dicts: {"cells":[(r,c),...], "type":"h"/"v"}
        # horizontal scans
        for r in range(self.rows):
            c = 0
            while c < self.cols:
                start = c
                b = self.grid[r][c]
                if not b:
                    c += 1; continue
                t = b.brick_type
                c2 = c+1
                while c2 < self.cols and self.grid[r][c2] and self.grid[r][c2].brick_type == t:
                    c2 += 1
                length = c2 - start
                if length >= 3:
                    cells = [(r, cc) for cc in range(start, c2)]
                    matches.append({"cells": cells, "orientation": "H", "type_id": t})
                c = c2
        # vertical scans
        for c in range(self.cols):
            r = 0
            while r < self.rows:
                start = r
                b = self.grid[r][c]
                if not b:
                    r += 1; continue
                t = b.brick_type
                r2 = r+1
                while r2 < self.rows and self.grid[r2][c] and self.grid[r2][c].brick_type == t:
                    r2 += 1
                length = r2 - start
                if length >= 3:
                    cells = [(rr, c) for rr in range(start, r2)]
                    matches.append({"cells": cells, "orientation": "V", "type_id": t})
                r = r2
        # Merge overlapping matches (same cell in multiple lists) into combined sets
        # We'll produce final groups via union-find like approach
        parent = {}
        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a
        def union(a,b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        all_cells = []
        for m_idx, m in enumerate(matches):
            for cell in m["cells"]:
                parent[cell] = cell
            all_cells.append(m)
        # union cells that appear in multiple matches
        for m in matches:
            cells = m["cells"]
            for i in range(len(cells)-1):
                union(cells[i], cells[i+1])
        # Also if a cell belongs to both a horizontal and vertical match, union those sets
        # Gather groups
        groups = {}
        for m in matches:
            for c in m["cells"]:
                root = find(c)
                groups.setdefault(root, set()).add(c)
        # Now produce final list
        final = []
        for grp in groups.values():
            final.append({"cells": list(grp)})
        return final

    def clear_matches(self, match_groups):
        # match_groups: list of {"cells":[(r,c),...]}
        # Analyze shapes and create special bricks appropriately, compute score
        total_score = 0
        to_clear = set()
        create_special = []  # tuples (r,c,special_type,associated_color)
        # Count per group length and detect shapes by local patterns
        for group in match_groups:
            cells = group["cells"]
            if not cells:
                continue
            length = len(cells)
            # find if they are aligned horizontally or vertically or cross
            rows = set(r for r,c in cells)
            cols = set(c for r,c in cells)
            # pick a representative brick_type (if any)
            rep = None
            for (r,c) in cells:
                b = self.grid[r][c]
                if b:
                    rep = b.brick_type
                    break
            if length >= 5:
                # color clear at one of the group's positions (prefer central)
                r0,c0 = cells[len(cells)//2]
                create_special.append((r0,c0,SpecialType.COLOR,rep))
                total_score += SCORE_FOR_5 * length
            elif length == 4:
                # spawn row or column clear depending on alignment
                # if all rows same -> row special; else -> column special
                if len(rows) == 1:
                    r0,c0 = cells[0]
                    create_special.append((r0,c0,SpecialType.ROW,rep))
                elif len(cols) == 1:
                    r0,c0 = cells[0]
                    create_special.append((r0,c0,SpecialType.COLUMN,rep))
                else:
                    # mixed; create bomb
                    r0,c0 = cells[0]
                    create_special.append((r0,c0,SpecialType.BOMB,rep))
                total_score += SCORE_FOR_4 * length
            else:
                # length == 3
                total_score += SCORE_FOR_3 * length
            for pos in cells:
                to_clear.add(pos)
        # clear tiles, but when a special is to be created, leave that spot (set special later)
        # We'll pick positions for specials: if chosen pos in to_clear, we will replace with special after clearing
        special_positions = {(r,c): (sp, col) for (r,c,sp,col) in create_special}
        # Apply clearing
        for (r,c) in list(to_clear):
            # if there is a special at the tile being cleared, trigger its effect
            b = self.grid[r][c]
            if not b:
                continue
            if b.special != SpecialType.NONE:
                # activate special
                extra = self._activate_special(r, c, b.special, b.brick_type)
                # extra is set of cells to clear; include them
                for pos in extra:
                    to_clear.add(pos)
            # remove tile
            self.grid[r][c] = None
        # After clearing initial set, create specials at intended positions
        for (r,c), (sp, rep_color) in special_positions.items():
            # place a special tile at (r,c) with rep_color; if spot is None (it should be), set special
            if self.in_bounds(r,c):
                self.grid[r][c] = Brick(r,c, brick_type=rep_color if rep_color is not None else random.randrange(len(TYPE_COLORS)), special=sp)
        return total_score

    def _activate_special(self, r, c, special, brick_type):
        # Return set of positions cleared by this special
        cleared = set()
        if special == SpecialType.ROW:
            for cc in range(self.cols):
                cleared.add((r,cc))
        elif special == SpecialType.COLUMN:
            for rr in range(self.rows):
                cleared.add((rr,c))
        elif special == SpecialType.BOMB:
            for rr in range(r-1, r+2):
                for cc in range(c-1, c+2):
                    if self.in_bounds(rr,cc):
                        cleared.add((rr,cc))
        elif special == SpecialType.COLOR:
            # clear all of same color across board
            for rr in range(self.rows):
                for cc in range(self.cols):
                    b = self.grid[rr][cc]
                    if b and b.brick_type == brick_type:
                        cleared.add((rr,cc))
        return cleared

    def collapse(self):
        # let bricks fall down column by column
        for c in range(self.cols):
            write_row = self.rows - 1
            for r in reversed(range(self.rows)):
                if self.grid[r][c] is not None:
                    if write_row != r:
                        self.grid[write_row][c] = self.grid[r][c]
                        self.grid[write_row][c].set_pos(write_row, c)
                        self.grid[r][c] = None
                    write_row -= 1
            # fill remaining above with None (to be refilled)
            for r in range(write_row, -1, -1):
                self.grid[r][c] = None

    def refill(self):
        for c in range(self.cols):
            for r in range(self.rows):
                if self.grid[r][c] is None:
                    self.grid[r][c] = self.random_brick(r,c)

    # Utility for debug or tests
    def print_board(self):
        for r in range(self.rows):
            print(" ".join(str(self.grid[r][c].brick_type) if self.grid[r][c] else " " for c in range(self.cols)))

class GameManager:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Brick Crush - Simple")
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("Arial", 20)
        self.big_font = pygame.font.SysFont("Arial", 32, bold=True)
        self.level_index = 0
        self.level = LEVELS[self.level_index]
        self.board = Board(GRID_ROWS, GRID_COLS)
        self.score = 0
        self.moves_left = self.level["moves"]
        self.selected = None  # (r,c)
        self.message = ""
        self.game_over = False
        self.win = False

    def run(self):
        running = True
        while running:
            dt = self.clock.tick(FPS) / 1000.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if not self.game_over:
                        self.handle_click(event.pos)
                    else:
                        # click to advance/reset
                        self.reset_level()
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_r:
                        self.reset_level()
            self.update()
            self.draw()
        pygame.quit()
        sys.exit()

    def handle_click(self, pos):
        x, y = pos
        gx = x - PADDING
        gy = y - PADDING - TOP_PANEL
        if gx < 0 or gy < 0:
            return
        c = gx // TILE_SIZE
        r = gy // TILE_SIZE
        if not (0 <= r < GRID_ROWS and 0 <= c < GRID_COLS):
            return
        if self.selected is None:
            self.selected = (r,c)
        else:
            r0,c0 = self.selected
            if (r0,c0) == (r,c):
                self.selected = None
                return
            # attempt swap
            ok, gained, chains = self.board.try_swap_and_resolve(r0,c0,r,c)
            if ok:
                self.score += int(gained)
                self.moves_left -= 1
                self.message = f"+{int(gained)} pts (chains: {chains})"
                self.selected = None
                self.check_game_end()
            else:
                self.message = "Invalid swap"
                # keep selection to let user pick again or clear
                self.selected = None

    def check_game_end(self):
        if self.score >= self.level["target"]:
            self.win = True
            self.game_over = True
            self.message = "Level Cleared! Click to continue."
        elif self.moves_left <= 0:
            self.win = False
            self.game_over = True
            self.message = "Out of moves! Click to retry."

    def reset_level(self):
        if self.win:
            # advance
            if self.level_index < len(LEVELS) - 1:
                self.level_index += 1
            else:
                # loop or stay
                self.level_index = 0
            self.level = LEVELS[self.level_index]
        # reset parameters
        self.board = Board(GRID_ROWS, GRID_COLS)
        self.score = 0
        self.moves_left = self.level["moves"]
        self.selected = None
        self.message = ""
        self.game_over = False
        self.win = False

    def update(self):
        pass  # reserved for animations / timers

    def draw_grid(self):
        # grid background
        board_x = PADDING
        board_y = PADDING + TOP_PANEL
        pygame.draw.rect(self.screen, GRID_BG, (board_x-4, board_y-4, GRID_COLS*TILE_SIZE+8, GRID_ROWS*TILE_SIZE+8), border_radius=8)
        for r in range(GRID_ROWS):
            for c in range(GRID_COLS):
                x = board_x + c * TILE_SIZE
                y = board_y + r * TILE_SIZE
                rect = pygame.Rect(x+4, y+4, TILE_SIZE-8, TILE_SIZE-8)
                b = self.board.grid[r][c]
                if b:
                    color = TYPE_COLORS[b.brick_type % len(TYPE_COLORS)]
                    pygame.draw.rect(self.screen, color, rect, border_radius=8)
                    # draw special marker
                    if b.special != SpecialType.NONE:
                        center = rect.center
                        # small white overlay circle
                        pygame.draw.circle(self.screen, (255,255,255), center, 8)
                else:
                    pygame.draw.rect(self.screen, (20,20,30), rect, border_radius=8)
                # highlight selection
                if self.selected == (r,c):
                    pygame.draw.rect(self.screen, HIGHLIGHT, rect, 3, border_radius=8)

    def draw_hud(self):
        # top panel background
        pygame.draw.rect(self.screen, (20,20,28), (0,0, WINDOW_WIDTH, TOP_PANEL))
        # texts
        level_text = self.big_font.render(f"Level {self.level_index+1}", True, TEXT_COLOR)
        self.screen.blit(level_text, (PADDING, 8))
        score_text = self.font.render(f"Score: {self.score}", True, TEXT_COLOR)
        self.screen.blit(score_text, (PADDING, 50))
        target_text = self.font.render(f"Target: {self.level['target']}", True, TEXT_COLOR)
        self.screen.blit(target_text, (PADDING+150, 50))
        moves_text = self.font.render(f"Moves: {self.moves_left}", True, TEXT_COLOR)
        self.screen.blit(moves_text, (PADDING+320, 50))
        msg_text = self.font.render(self.message, True, TEXT_COLOR)
        self.screen.blit(msg_text, (PADDING+460, 50))
        # small legend for specials
        legend_y = 82
        self.screen.blit(self.font.render("Specials:", True, TEXT_COLOR), (PADDING, legend_y))
        l_x = PADDING + 90
        pygame.draw.rect(self.screen, (200,200,200), (l_x, legend_y+4, 18, 18))
        self.screen.blit(self.font.render("- special tile", True, TEXT_COLOR), (l_x+30, legend_y))
        # instructions
        instr = self.font.render("Click two adjacent tiles to swap. R to restart.", True, TEXT_COLOR)
        self.screen.blit(instr, (PADDING+320, 12))

    def draw(self):
        self.screen.fill(BG_COLOR)
        self.draw_hud()
        self.draw_grid()
        if self.game_over:
            # overlay message
            rect = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
            rect.fill((5,5,5,160))
            self.screen.blit(rect, (0,0))
            m = "YOU WIN!" if self.win else "YOU LOSE!"
            text = self.big_font.render(m, True, (255,255,255))
            sub = self.font.render(self.message or "Click to continue.", True, (220,220,220))
            self.screen.blit(text, (WINDOW_WIDTH//2 - text.get_width()//2, WINDOW_HEIGHT//2 - 40))
            self.screen.blit(sub, (WINDOW_WIDTH//2 - sub.get_width()//2, WINDOW_HEIGHT//2 + 10))
        pygame.display.flip()

if __name__ == "__main__":
    gm = GameManager()
    gm.run()
