#!/usr/bin/env python3
"""Caught Red-Pawed: a guilty dog beside a ruined Christmas dinner.
Pure-stdlib flat-vector rasterizer (2x supersampling) writing a PNG."""
import math, os, struct, zlib

W = H = 1024
S = 2                      # supersample factor
CW, CH = W * S, H * S
buf = bytearray(CW * CH * 3)

def C(hexs):
    return tuple(int(hexs[i:i+2], 16) for i in (0, 2, 4))

INK   = C("3a2418"); WALL = C("f6e3bd"); WALL2 = C("eed3a4")
FLOOR = C("9a6438"); FLOOR2 = C("86552e"); RUG = C("b5342c"); RUG2 = C("d9a441")
GREEN = C("2e6b3e"); GREEN2 = C("3f8a50"); RED = C("c62f2f"); RED2 = C("e0483c")
CREAM = C("fff6e3"); WHITE = C("ffffff"); GOLD = C("e9b949")
DOG = C("c98a4b"); DOG2 = C("a96f35"); MUZZ = C("f3ddba"); SAUCE = C("b01e24")
NIGHT = C("274b6d"); WOOD = C("7a4a26"); WOOD2 = C("5f3719")

def px(x, y, col):
    if 0 <= x < CW and 0 <= y < CH:
        i = (y * CW + x) * 3
        buf[i:i+3] = bytes(col)

def rect(x, y, w, h, col):
    x0, y0 = int(x*S), int(y*S); x1, y1 = int((x+w)*S), int((y+h)*S)
    row = bytes(col) * max(0, x1-x0)
    for yy in range(max(0, y0), min(CH, y1)):
        i = (yy*CW + max(0, x0)) * 3
        buf[i:i+len(row)] = row

def span(yy, x0, x1, col):
    x0, x1 = max(0, x0), min(CW-1, x1)
    if 0 <= yy < CH and x1 >= x0:
        i = (yy*CW + x0) * 3
        buf[i:i+(x1-x0+1)*3] = bytes(col) * (x1-x0+1)

def ellipse(cx, cy, rx, ry, col, rot=0.0):
    if rot == 0.0:  # fast scanline path
        for yy in range(int((cy-ry)*S), int((cy+ry)*S)+1):
            dy = (yy/S - cy) / ry
            if abs(dy) <= 1.0:
                dx = rx * math.sqrt(1.0 - dy*dy)
                span(yy, int((cx-dx)*S), int((cx+dx)*S), col)
        return
    cr, sr = math.cos(rot), math.sin(rot)
    # row extent of a rotated ellipse, then solve the quadratic per row
    ey = math.sqrt((rx*sr)**2 + (ry*cr)**2)
    A = (cr/rx)**2 + (sr/ry)**2
    for yy in range(int((cy-ey)*S), int((cy+ey)*S)+1):
        dy = yy/S - cy
        B = 2*dy*cr*sr*(1/rx**2 - 1/ry**2)
        Cc = dy*dy*((sr/rx)**2 + (cr/ry)**2) - 1.0
        disc = B*B - 4*A*Cc
        if disc >= 0:
            sq = math.sqrt(disc)
            span(yy, int((cx+(-B-sq)/(2*A))*S), int((cx+(-B+sq)/(2*A))*S), col)

def ring(cx, cy, rx, ry, thick, col, rot=0.0, a0=0.0, a1=6.2832):
    steps = max(24, int(max(rx, ry) * 2))
    for i in range(steps+1):
        a = a0 + (a1-a0) * i / steps
        x, y = cx + rx*math.cos(a), cy + ry*math.sin(a)
        if rot:
            dx, dy = x-cx, y-cy
            x = cx + dx*math.cos(rot) - dy*math.sin(rot)
            y = cy + dx*math.sin(rot) + dy*math.cos(rot)
        ellipse(x, y, thick/2, thick/2, col)

def poly(pts, col):
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys)*S), int(max(ys)*S)+1):
        y = yy / S; nodes = []
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]+pts[:1]):
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y-y1) * (x2-x1) / (y2-y1))
        nodes.sort()
        for a, b in zip(nodes[::2], nodes[1::2]):
            span(yy, int(a*S), int(b*S), col)

def line(x1, y1, x2, y2, thick, col):
    n = max(2, int(math.hypot(x2-x1, y2-y1) / max(2.0, thick/3)))
    for i in range(n+1):
        ellipse(x1+(x2-x1)*i/n, y1+(y2-y1)*i/n, thick/2, thick/2, col)

def poly_out(pts, col, thick=5):
    poly(pts, col)
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]+pts[:1]):
        line(x1, y1, x2, y2, thick, INK)

def ell_out(cx, cy, rx, ry, col, thick=5, rot=0.0):
    ellipse(cx, cy, rx, ry, INK, rot)
    ellipse(cx, cy, rx-thick, ry-thick, col, rot)

# tiny 5x7 bitmap font (only glyphs the speech bubble needs)
FONT = {
 'I': ["#####","..#..","..#..","..#..","..#..","..#..","#####"],
 'T': ["#####","..#..","..#..","..#..","..#..","..#..","..#.."],
 'W': ["#...#","#...#","#...#","#.#.#","#.#.#","##.##","#...#"],
 'A': [".###.","#...#","#...#","#####","#...#","#...#","#...#"],
 'S': [".####","#....","#....",".###.","....#","....#","####."],
 'N': ["#...#","##..#","##..#","#.#.#","#..##","#..##","#...#"],
 "'": ["..#..","..#..",".#...",".....",".....",".....","....."],
 'M': ["#...#","##.##","#.#.#","#.#.#","#...#","#...#","#...#"],
 'E': ["#####","#....","#....","####.","#....","#....","#####"],
 '.': [".....",".....",".....",".....",".....",".##..",".##.."],
 ' ': ["....."]*7,
}
def text(cx, cy, s, scale, col):
    w = len(s) * 6 * scale - scale
    x = cx - w/2
    for ch in s:
        g = FONT[ch]
        for r, row in enumerate(g):
            for c, bit in enumerate(row):
                if bit == '#':
                    rect(x + c*scale, cy + r*scale, scale, scale, col)
        x += 6 * scale

def background():
    rect(0, 0, W, 700, WALL)
    for x in range(0, W, 128):            # subtle wall panels
        rect(x, 0, 4, 700, WALL2)
    rect(0, 688, W, 14, WOOD2)            # skirting
    rect(0, 700, W, 324, FLOOR)
    for i, y in enumerate(range(730, 1024, 58)):   # floor planks
        rect(0, y, W, 5, FLOOR2)
        rect((i*337) % 900, y-28, 5, 28, FLOOR2)
    ellipse(512, 905, 470, 105, INK)      # rug
    ellipse(512, 905, 462, 98, RUG)
    ellipse(512, 905, 400, 76, RUG2)
    ellipse(512, 905, 386, 68, RUG)
    # window with snow, top-left
    rect(52, 58, 232, 292, INK); rect(64, 70, 208, 268, NIGHT)
    ellipse(228, 118, 26, 26, CREAM)      # moon
    for (x, y, r) in [(100,110,5),(150,180,6),(110,260,5),(200,300,6),
                      (240,220,4),(90,320,4),(170,90,4),(250,150,5)]:
        ellipse(x, y, r, r, WHITE)
    poly([(64,338),(64,300),(140,272),(205,306),(272,286),(272,338)], WHITE)
    rect(168, 70, 8, 268, INK); rect(64, 196, 208, 8, INK)
    rect(40, 348, 256, 14, WOOD)
    # sagging garland across the top, one end fallen
    pts = [(300+ i*36, 46 + 46*math.sin(i/13*math.pi)) for i in range(14)]
    for a, b in zip(pts, pts[1:]):
        line(a[0], a[1], b[0], b[1], 13, GREEN)
    for i, (x, y) in enumerate(pts):
        ellipse(x, y+8, 9, 9, [RED2, GOLD, C("7fc4e8")][i % 3])
    line(768, 52, 812, 168, 11, GREEN)    # fallen strand
    ellipse(816, 182, 10, 10, RED2); ellipse(800, 128, 8, 8, GOLD)
    # wreath, top-right
    ring(902, 150, 62, 62, 30, GREEN)
    ring(902, 150, 62, 62, 12, GREEN2)
    for a in range(0, 360, 45):
        ellipse(902+62*math.cos(math.radians(a)), 150+62*math.sin(math.radians(a)), 8, 8, RED2)
    poly_out([(902,214),(872,188),(902,196),(932,188)], RED, 4)  # bow

def table():
    # tilted, half-collapsed dinner table behind the dog
    poly_out([(118,560),(906,612),(872,668),(150,622)], WOOD, 6)      # top
    poly_out([(118,560),(906,612),(896,640),(128,590)], CREAM, 5)      # cloth
    for x in range(160, 880, 72):          # cloth red checks along edge
        y = 588 + (x-128) * 52/768
        poly([(x,y),(x+30,y+2),(x+28,y+22),(x-2,y+20)], RED)
    line(190, 622, 168, 838, 26, WOOD2)    # legs (one buckled)
    line(168, 838, 236, 856, 22, WOOD2)
    line(820, 652, 872, 842, 26, WOOD2)
    line(560, 640, 548, 800, 20, WOOD)
    # empty serving platter where the turkey was: sauce smear + one bone
    ell_out(212, 540, 102, 28, WHITE, 5)
    ellipse(208, 540, 64, 15, SAUCE)
    line(168, 536, 252, 528, 13, CREAM)
    ellipse(164, 530, 13, 13, CREAM); ellipse(164, 544, 13, 13, CREAM)
    ellipse(256, 522, 13, 13, CREAM); ellipse(256, 536, 13, 13, CREAM)
    # smashed plates + shards on the cloth and floor
    ell_out(640, 588, 62, 17, WHITE, 5)
    ellipse(640, 588, 34, 9, C("d8e2ea"))
    for pts in [[(712,606),(752,596),(736,624)],[(150,640),(196,634),(172,664)],
                [(796,884),(852,874),(826,906)],[(120,872),(168,864),(146,894)]]:
        poly_out(pts, WHITE, 4)
    # toppled wine glass, red spill crawling off the table edge
    poly_out([(742,560),(786,552),(780,592),(748,598)], C("bcd9e8"), 4)
    line(764, 596, 792, 622, 7, C("bcd9e8"))
    ellipse(770, 580, 20, 12, SAUCE)
    poly([(792,618),(830,624),(824,700),(806,742),(796,700)], SAUCE)
    ellipse(812, 756, 34, 12, SAUCE)
    # fallen candle, wax puddle, smoke curl
    line(470, 596, 548, 578, 20, CREAM)
    ellipse(556, 576, 14, 10, GOLD)
    ring(572, 540, 16, 26, 5, C("9a8f80"), 0, 3.4, 6.0)
    # bent spoon + fallen place card on the floor
    line(206, 902, 272, 884, 8, C("c9d2da"))
    ellipse(284, 882, 20, 12, C("c9d2da"), -0.3)
    poly_out([(856,796),(926,812),(918,848),(848,832)], CREAM, 4)
    line(866, 818, 910, 828, 5, INK)
    # turkey carcass on the floor, right side: ribs + drumstick bone
    line(806, 744, 748, 776, 13, CREAM)
    ellipse(744, 770, 13, 13, CREAM); ellipse(744, 786, 13, 13, CREAM)
    # overturned chair, right: legs in the air
    poly_out([(824,640),(916,618),(934,676),(842,700)], WOOD, 6)
    line(840, 646, 806, 560, 18, WOOD2); line(910, 628, 896, 536, 18, WOOD2)
    line(852, 694, 830, 782, 16, WOOD2); line(922, 672, 940, 756, 16, WOOD2)
    # gravy spill where the boat landed, left
    ellipse(150, 820, 62, 16, C("8a4d1f"))
def pawprint(x, y, s, rot=0.0):
    ellipse(x, y, 16*s, 13*s, SAUCE, rot)
    for dx, dy in [(-18,-14),(-6,-20),(7,-20),(18,-13)]:
        ellipse(x+dx*s, y+dy*s, 6.5*s, 8*s, SAUCE, rot)

def dog():
    # sauce paw-print trail: table -> dog (the evidence)
    for (x, y, s) in [(150,932,1.0),(238,958,0.9)]:
        pawprint(x, y, s)
    # tail frozen mid-wag, right side, with motion arcs
    ring(672, 806, 78, 100, 42, DOG2, 0.5, -0.6, 1.9)
    # sitting body + cream belly
    ell_out(468, 742, 196, 178, DOG, 7)
    ellipse(468, 782, 118, 128, MUZZ)
    # haunches
    ell_out(310, 842, 74, 62, DOG, 6, 0.4)
    ell_out(626, 842, 74, 62, DOG, 6, -0.4)
    # front legs; left paw planted ON the empty plate, right paw saucy
    line(396, 806, 372, 918, 72, INK); line(396, 806, 372, 918, 58, DOG)
    line(544, 806, 572, 918, 72, INK); line(544, 806, 572, 918, 58, DOG)
    ell_out(366, 952, 118, 34, WHITE, 6)          # the empty plate
    ellipse(366, 952, 74, 19, SAUCE)              # licked-clean sauce ring
    ellipse(366, 948, 40, 12, CREAM)
    ell_out(360, 934, 62, 32, DOG, 6)             # paw on plate
    for dx in (-30, -10, 10, 30):
        line(360+dx, 918, 360+dx, 940, 5, INK)
    ell_out(580, 938, 62, 32, DOG, 6)
    for dx in (-30, -10, 10, 30):
        line(580+dx, 922, 580+dx, 944, 5, INK)
    ellipse(596, 926, 26, 14, SAUCE)              # sauce on right paw
    ellipse(614, 940, 14, 9, SAUCE)
    # collar + bell + bone tag
    ring(468, 612, 132, 52, 30, GREEN, 0, 0.25, 2.9)
    ell_out(468, 668, 24, 24, GOLD, 5)
    line(452, 676, 484, 676, 5, INK)
    # floppy ears, pinned back (guilty)
    ell_out(306, 452, 58, 128, DOG2, 7, 0.28)
    ell_out(630, 452, 58, 128, DOG2, 7, -0.28)
    ellipse(312, 470, 30, 92, C("8a5527"), 0.28)
    ellipse(624, 470, 30, 92, C("8a5527"), -0.28)
    # big head
    ell_out(468, 438, 178, 162, DOG, 7)
    ellipse(468, 356, 120, 66, C("d69c5c"))       # forehead light
    # Santa hat, knocked sideways: cone flops to the left, pom-pom clear
    poly_out([(392,318),(596,262),(512,164),(424,192),(356,262)], RED, 6)
    poly_out([(424,192),(356,262),(318,214)], RED2, 6)
    ell_out(312, 206, 36, 36, WHITE, 6)           # pom-pom
    line(380, 326, 604, 266, 46, INK)
    line(380, 326, 604, 266, 36, WHITE)           # brim
    # muzzle covered in red sauce
    ell_out(468, 528, 104, 72, MUZZ, 6)
    ellipse(468, 512, 92, 52, SAUCE)              # sauce mask on muzzle
    ellipse(420, 486, 40, 26, SAUCE); ellipse(522, 492, 36, 24, SAUCE)
    ellipse(468, 560, 58, 30, MUZZ)               # chin showing through
    for (x, y, r) in [(402,548,12),(536,544,11)]:
        ellipse(x, y, r, r+8, SAUCE)              # drips
    ell_out(468, 498, 42, 30, INK, 4)             # nose
    ellipse(452, 488, 13, 8, C("6e4a3a"))
    # tiny innocent mouth under the sauce
    ring(468, 556, 34, 20, 6, INK, 0, 0.35, 2.8)
    # wide guilty eyes, pupils slid sideways toward the viewer
    for cx in (392, 544):
        ell_out(cx, 428, 46, 54, WHITE, 6)
        ellipse(cx-16, 436, 19, 23, INK)
        ellipse(cx-22, 426, 7, 9, WHITE)
    # raised brows, high and worried
    ring(392, 392, 52, 34, 10, INK, 0, 3.5, 5.9)
    ring(544, 392, 52, 34, 10, INK, 0, 3.5, 5.9)
    # cat witness at the left, paw pointing straight at the culprit
    ell_out(178, 748, 52, 46, C("5a5f6e"), 6)
    poly_out([(140,720),(132,676),(168,704)], C("5a5f6e"), 5)
    poly_out([(216,720),(224,676),(188,704)], C("5a5f6e"), 5)
    poly([(146,706),(142,688),(158,700)], C("e88aa0"))
    poly([(210,706),(214,688),(198,700)], C("e88aa0"))
    ellipse(158, 744, 9, 12, GOLD); ellipse(198, 744, 9, 12, GOLD)
    ellipse(161, 746, 3, 8, INK); ellipse(201, 746, 3, 8, INK)
    poly([(172,762),(184,762),(178,770)], C("e88aa0"))
    line(224, 782, 292, 748, 24, C("5a5f6e"))   # accusing paw
    ell_out(300, 746, 17, 15, C("5a5f6e"), 4)
    # speech bubble: the lie
    poly_out([(648,470),(716,402),(756,452)], WHITE, 5)
    ell_out(788, 362, 172, 94, WHITE, 6)
    text(788, 314, "IT WASN'T", 5, INK)
    text(788, 364, "ME.", 5, RED)

def save_png(path):
    # downscale 2x (box average) then encode PNG with stdlib only
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        r0 = (2*y)*CW*3; r1 = (2*y+1)*CW*3
        for x in range(W):
            i0 = r0 + 6*x; i1 = r1 + 6*x
            for c in range(3):
                raw.append((buf[i0+c]+buf[i0+3+c]+buf[i1+c]+buf[i1+3+c])//4)
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag+data) & 0xffffffff))
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    os.chmod(path, 0o644)

def main():
    background()
    table()
    dog()
    out = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"), "entry.png")
    save_png(out)
    print("wrote", out, os.path.getsize(out), "bytes")

if __name__ == "__main__":
    main()
