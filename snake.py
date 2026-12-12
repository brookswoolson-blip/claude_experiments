"""
Classic Snake — standard library only (tkinter).

Controls:
    Arrow keys  - move
    Space       - pause / resume
    R           - restart after game over
    Esc         - quit
"""

import random
import tkinter as tk

# ----- Settings -----
CELL = 20            # pixel size of one grid cell
COLS = 30            # grid width in cells
ROWS = 22            # grid height in cells
START_SPEED = 120    # ms per step at the start
MIN_SPEED = 50       # fastest allowed (ms per step)
SPEEDUP = 3          # ms faster per food eaten

BG = "#111111"
SCORE_BG = '#583759'
GRID = "#1a1a1a"
SNAKE_HEAD = "#7CFC00"
SNAKE_BODY = "#32CD32"
FOOD = "#FF4136"
TEXT = "#FFFFFF"

DIRECTIONS = {
    "Up": (0, -1),
    "Down": (0, 1),
    "Left": (-1, 0),
    "Right": (1, 0),
}


class SnakeGame:
    def __init__(self, root):
        self.root = root
        root.title("Snake")
        root.resizable(False, False)

        self.score_var = tk.StringVar()
        tk.Label(root, textvariable=self.score_var, font=("Helvetica", 14, "bold"),
                 bg=SCORE_BG, fg=TEXT, anchor="w", padx=8).pack(fill="x")

        self.canvas = tk.Canvas(root, width=COLS * CELL, height=ROWS * CELL,
                                bg=BG, highlightthickness=0)
        self.canvas.pack()

        for key in DIRECTIONS:
            root.bind(f"<{key}>", self.on_direction)
        root.bind("<space>", self.toggle_pause)
        root.bind("<r>", self.restart)
        root.bind("<R>", self.restart)
        root.bind("<Escape>", lambda e: root.destroy())

        self.high_score = 0
        self.after_id = None
        self.reset()

    # ----- Game state -----
    def reset(self):
        mid_x, mid_y = COLS // 2, ROWS // 2
        self.snake = [(mid_x, mid_y), (mid_x - 1, mid_y), (mid_x - 2, mid_y)]
        self.direction = (1, 0)
        self.pending = []          # queued turns so quick key presses aren't lost
        self.score = 0
        self.speed = START_SPEED
        self.paused = False
        self.game_over = False
        self.food = self.place_food()
        self.update_score()
        self.draw()
        self.schedule()

    def place_food(self):
        free = [(x, y) for x in range(COLS) for y in range(ROWS)
                if (x, y) not in self.snake]
        return random.choice(free) if free else None

    def update_score(self):
        self.score_var.set(f"Score: {self.score}    Best: {self.high_score}")

    # ----- Input -----
    def on_direction(self, event):
        if self.game_over or self.paused:
            return
        new = DIRECTIONS[event.keysym]
        last = self.pending[-1] if self.pending else self.direction
        # Ignore reversing straight into yourself or repeating the same direction
        if new != last and new != (-last[0], -last[1]) and len(self.pending) < 3:
            self.pending.append(new)

    def toggle_pause(self, _event=None):
        if self.game_over:
            return
        self.paused = not self.paused
        if self.paused:
            self.draw()
            self.center_text("PAUSED", "Press Space to resume")
        else:
            self.schedule()

    def restart(self, _event=None):
        if self.game_over:
            self.reset()

    # ----- Loop -----
    def schedule(self):
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
        self.after_id = self.root.after(self.speed, self.step)

    def step(self):
        self.after_id = None
        if self.paused or self.game_over:
            return

        if self.pending:
            self.direction = self.pending.pop(0)

        hx, hy = self.snake[0]
        dx, dy = self.direction
        new_head = (hx + dx, hy + dy)

        ate = new_head == self.food
        # The tail moves away this step unless we're eating, so it's safe to enter
        body = self.snake if ate else self.snake[:-1]

        if (not 0 <= new_head[0] < COLS or not 0 <= new_head[1] < ROWS
                or new_head in body):
            self.end_game()
            return

        self.snake.insert(0, new_head)
        if ate:
            self.score += 1
            self.high_score = max(self.high_score, self.score)
            self.speed = max(MIN_SPEED, self.speed - SPEEDUP)
            self.food = self.place_food()
            self.update_score()
            if self.food is None:      # board full: you win
                self.draw()
                self.game_over = True
                self.center_text("YOU WIN!", "Press R to play again")
                return
        else:
            self.snake.pop()

        self.draw()
        self.schedule()

    def end_game(self):
        self.game_over = True
        self.draw()
        self.center_text("GAME OVER", f"Score: {self.score}  —  Press R to restart")

    # ----- Drawing -----
    def draw(self):
        c = self.canvas
        c.delete("all")
        for x in range(0, COLS * CELL, CELL):
            c.create_line(x, 0, x, ROWS * CELL, fill=GRID)
        for y in range(0, ROWS * CELL, CELL):
            c.create_line(0, y, COLS * CELL, y, fill=GRID)

        if self.food:
            fx, fy = self.food
            c.create_oval(fx * CELL + 3, fy * CELL + 3,
                          fx * CELL + CELL - 3, fy * CELL + CELL - 3,
                          fill=FOOD, outline="")

        for i, (x, y) in enumerate(self.snake):
            c.create_rectangle(x * CELL + 1, y * CELL + 1,
                               x * CELL + CELL - 1, y * CELL + CELL - 1,
                               fill=SNAKE_HEAD if i == 0 else SNAKE_BODY, outline="")

    def center_text(self, title, subtitle):
        w, h = COLS * CELL, ROWS * CELL
        self.canvas.create_text(w / 2, h / 2 - 15, text=title, fill=TEXT,
                                font=("Helvetica", 28, "bold"))
        self.canvas.create_text(w / 2, h / 2 + 20, text=subtitle, fill=TEXT,
                                font=("Helvetica", 13))


def main():
    root = tk.Tk()
    root.configure(bg=BG)
    SnakeGame(root)
    root.mainloop()


if __name__ == "__main__":
    main()
