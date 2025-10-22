# dot_runner.py
# Dot Runner — 파이썬(Pygame) 초미니 도트게임
# 조작: 방향키 이동 / 스페이스(또는 엔터)로 시작·재시작
import pygame, random, time

# -------- 설정값 --------
GRID = 16          # 16x16 논리 그리드
TILE = 8           # 1칸 = 8px
SCALE = 4          # 화면 확대 배율
WIDTH = GRID * TILE * SCALE
HEIGHT = GRID * TILE * SCALE

# 색상
BG      = (27, 31, 35)
PLAYER  = (123, 211, 137)
ENEMY   = (255, 89, 100)
COIN    = (255, 224, 102)
TEXT    = (230, 237, 243)
HUD     = (88, 166, 255)
SHADOW  = (14, 17, 19)

def clamp(v, lo, hi): return max(lo, min(hi, v))

def main():
    pygame.init()
    pygame.display.set_caption("Dot Runner (Python)")
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    clock = pygame.time.Clock()
    font_big = pygame.font.SysFont("consolas", 24 * SCALE // 2)
    font_mid = pygame.font.SysFont("consolas", 14 * SCALE // 2)
    font_small = pygame.font.SysFont("consolas", 12 * SCALE // 2)

    # 논리 캔버스(작게 그렸다가 확대 표출)
    logic_surface = pygame.Surface((GRID * TILE, GRID * TILE))

    # 상태
    state = "menu"   # "menu" | "playing" | "gameover"
    score = 0
    best = 0
    player = {"x": 8, "y": 12}
    enemies = []     # dict: x, y(float), speed
    coins = []       # dict: x, y
    enemy_timer = 0
    coin_timer = 0
    move_timer = 0

    def reset():
        nonlocal score, player, enemies, coins, enemy_timer, coin_timer, move_timer
        score = 0
        player = {"x": 8, "y": 12}
        enemies = []
        coins = []
        enemy_timer = 0
        coin_timer = 0
        move_timer = 0

    def spawn_enemy():
        return {"x": random.randint(0, GRID - 1),
                "y": -1.0,
                "speed": 2.0 + random.random() * 2.5}

    def spawn_coin():
        return {"x": random.randint(0, GRID - 1),
                "y": random.randint(0, GRID - 6)}

    def draw_pixel_rect(surf, gx, gy, color):
        # 논리 좌표(gx,gy) 한 칸을 8x8 픽셀로 그림
        rect = pygame.Rect(gx * TILE, gy * TILE, TILE, TILE)
        surf.fill(color, rect)

    def draw_text_center(target, text, font, color, y):
        img = font.render(text, True, color)
        x = (target.get_width() - img.get_width()) // 2
        target.blit(img, (x, y))

    running = True
    last = time.perf_counter()

    while running:
        # ----- 이벤트 처리 -----
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_SPACE, pygame.K_RETURN):
                    if state in ("menu", "gameover"):
                        reset()
                        state = "playing"

        # ----- 시간 계산 -----
        now = time.perf_counter()
        dt = min(0.033, now - last)  # 초
        last = now

        keys = pygame.key.get_pressed()

        # ----- 업데이트 -----
        if state == "playing":
            # 이동(틱당 한 칸)
            move_timer += dt
            if move_timer >= 0.12:
                move_timer = 0
                dx = dy = 0
                if keys[pygame.K_LEFT]:  dx -= 1
                if keys[pygame.K_RIGHT]: dx += 1
                if keys[pygame.K_UP]:    dy -= 1
                if keys[pygame.K_DOWN]:  dy += 1
                player["x"] = clamp(player["x"] + dx, 0, GRID - 1)
                player["y"] = clamp(player["y"] + dy, 0, GRID - 1)

            # 스폰 타이머
            enemy_timer -= dt
            if enemy_timer <= 0:
                enemies.append(spawn_enemy())
                enemy_timer = max(0.25, 0.9 - score * 0.02)  # 점수 오를수록 더 자주 등장

            coin_timer -= dt
            if coin_timer <= 0:
                coins.append(spawn_coin())
                coin_timer = 1.2 + random.random() * 1.0

            # 적 이동(아래로 떨어짐)
            for en in enemies:
                en["y"] += en["speed"] * dt

            # 화면 밖 적 제거
            enemies = [en for en in enemies if en["y"] <= GRID]

            # 코인 먹기
            i = 0
            while i < len(coins):
                c = coins[i]
                if c["x"] == player["x"] and c["y"] == player["y"]:
                    coins.pop(i)
                    score += 1
                else:
                    i += 1

            # 충돌(적과 같은 칸)
            for en in enemies:
                if int(round(en["x"])) == player["x"] and int(round(en["y"])) == player["y"]:
                    best = max(best, score)
                    state = "gameover"
                    break

        # ----- 그리기(논리표면) -----
        logic_surface.fill(BG)

        # 테두리 그늘
        pygame.draw.rect(logic_surface, SHADOW, (0, 0, GRID * TILE, TILE))                    # 위
        pygame.draw.rect(logic_surface, SHADOW, (0, (GRID-1)*TILE, GRID*TILE, TILE))          # 아래
        pygame.draw.rect(logic_surface, SHADOW, (0, 0, TILE, GRID * TILE))                    # 좌
        pygame.draw.rect(logic_surface, SHADOW, ((GRID-1)*TILE, 0, TILE, GRID * TILE))        # 우

        # 코인/적/플레이어
        for c in coins:
            draw_pixel_rect(logic_surface, c["x"], c["y"], COIN)
        for en in enemies:
            draw_pixel_rect(logic_surface, int(round(en["x"])), int(round(en["y"])), ENEMY)
        draw_pixel_rect(logic_surface, player["x"], player["y"], PLAYER)

        # HUD
        # 작은 폰트는 논리표면에 직접 그리면 흐려질 수 있어요. 아래는 큰 화면쪽에 오버레이합니다.

        # ----- 화면으로 스케일 업 표시 -----
        # 논리(작은) 화면을 확대해서 뿌리기 (최근림 = '최근접')
        scaled = pygame.transform.scale(logic_surface, (WIDTH, HEIGHT))
        screen.blit(scaled, (0, 0))

        # 텍스트 HUD와 패널은 큰 화면에 그리기
        draw_text_center(screen, f"SCORE {score}", font_mid, HUD, 8)
        draw_text_center(screen, f"BEST {best}", font_small, TEXT, 40)

        if state == "menu":
            draw_text_center(screen, "DOT RUNNER", font_big, TEXT, HEIGHT//2 - 60)
            draw_text_center(screen, "Collect ★, dodge ■", font_mid, HUD, HEIGHT//2 - 10)
            draw_text_center(screen, "Press SPACE / ENTER", font_small, TEXT, HEIGHT//2 + 30)
        elif state == "gameover":
            draw_text_center(screen, "GAME OVER", font_big, TEXT, HEIGHT//2 - 60)
            draw_text_center(screen, f"Score {score}", font_mid, HUD, HEIGHT//2 - 10)
            draw_text_center(screen, "Press SPACE / ENTER", font_small, TEXT, HEIGHT//2 + 30)

        pygame.display.flip()
        clock.tick(60)

    pygame.quit()

if __name__ == "__main__":
    main()
